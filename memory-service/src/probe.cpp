// engram-probe: a client of engram-memory, as a Spark is one: HELLO, WELCOME, its own queues, RDMA READ. It compares what the card brings with
// the raw shards on this machine's drive, read separately, and times the two shapes the engine uses.
//   engram-probe --tables tables.txt --shards DIR --rank 0 --to 192.0.2.1:18611 [--from ADDRESS] [--rows 4096] [--queues 16] [--reads 16] [--seconds 2] [--limit-ms 50]
//                [--single]     one post a read instead of chains
//                [--hold]       after the checks: keep reading, a line a second, until the line ends (exit 5) or a read fails or is late (exit 6)
//   engram-probe --ask 192.0.2.1:18611        only "are you there": status and text; exit 0 ready, 4 any other status, 1 no answer within 2 s
// Exit 0: every byte equal. 1: a fault or a difference. 4: the service refused; its status and text are printed.
#include <fcntl.h>
#include <poll.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <unistd.h>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <random>
#include "card.h"
#include "tables.h"

using Clock = std::chrono::steady_clock;
static double us(Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double, std::micro>(b - a).count(); }
[[noreturn]] static void fail(const std::string& s) { throw std::runtime_error(s + (errno ? std::string(" (") + strerror(errno) + ")" : "")); }

struct Read { uint64_t at; uint32_t rkey, bytes; uint8_t* to; };

struct Reader {
    Card card;
    ibv_cq* cq = nullptr;
    std::vector<ibv_qp*> qps;
    proto::Hello hello;
    uint32_t reads = 0;
    int fd = -1;
    bool chain = true;

    /// All of `list`, spread over the queues, each queue never holding more than `reads`; the time until the last byte is here. Reads go out in
    /// chains, one doorbell and one completion a chain. MEASURED on an x86 host, loopback: 60 rows 7.0 us instead of 20.3, 24,576 rows 1.5 ms instead of 8.1.
    double run(const std::vector<Read>& list, const ibv_mr* mr, double limit_us) {
        const auto t0 = Clock::now();
        const uint32_t half = std::max(1u, reads / 2);
        std::vector<uint32_t> busy(qps.size(), 0);
        size_t next = 0, done = 0;
        ibv_wc wc[64];
        ibv_send_wr wr[proto::kMaxReads];
        ibv_sge sge[proto::kMaxReads];
        while (done < list.size()) {
            for (size_t q = 0; q < qps.size() && next < list.size(); ++q) {
                const uint32_t n = std::min<size_t>(chain ? std::min(half, reads - busy[q]) : std::min(1u, reads - busy[q]), list.size() - next);
                if (n == 0) continue;
                for (uint32_t k = 0; k < n; ++k) {
                    const Read& r = list[next + k];
                    sge[k] = {reinterpret_cast<uint64_t>(r.to), r.bytes, mr->lkey};
                    wr[k] = {};
                    wr[k].next = k + 1 < n ? &wr[k + 1] : nullptr;
                    wr[k].wr_id = q << 32 | n;
                    wr[k].sg_list = &sge[k];
                    wr[k].num_sge = 1;
                    wr[k].opcode = IBV_WR_RDMA_READ;
                    wr[k].send_flags = k + 1 < n ? 0 : IBV_SEND_SIGNALED;
                    wr[k].wr.rdma.remote_addr = r.at;
                    wr[k].wr.rdma.rkey = r.rkey;
                }
                ibv_send_wr* bad = nullptr;
                if (int e = ibv_post_send(qps[q], wr, &bad)) { errno = e; fail("post"); }
                busy[q] += n;
                next += n;
            }
            const int n = ibv_poll_cq(cq, 64, wc);
            if (n < 0) fail("poll");
            for (int i = 0; i < n; ++i) {
                if (wc[i].status != IBV_WC_SUCCESS) { errno = 0; fail(std::string("a read failed: ") + ibv_wc_status_str(wc[i].status)); }
                busy[wc[i].wr_id >> 32] -= wc[i].wr_id & 0xffffffff;
                done += wc[i].wr_id & 0xffffffff;
            }
            if (n == 0 && us(t0, Clock::now()) > limit_us) { errno = 0; fail("a batch is not complete after " + std::to_string(static_cast<int>(limit_us / 1000)) + " ms"); }
        }
        return us(t0, Clock::now());
    }
};

static std::vector<uint8_t> shard_rows(int fd, uint64_t at, size_t each, uint64_t row) {
    std::vector<uint8_t> v(each);
    if (pread(fd, v.data(), each, at + each * row) != static_cast<ssize_t>(each)) fail("reading the shard");
    return v;
}

/// Connect, one HELLO, one WELCOME, whose status and text are printed; 2 s for each step. The open socket and the answer.
static std::pair<int, proto::Bytes> greet(const std::string& to, const proto::Bytes& hello) {
    sockaddr_in sa{};
    sa.sin_family = AF_INET;
    sa.sin_port = htons(std::stoul(to.substr(to.find(':') + 1)));
    inet_pton(AF_INET, to.substr(0, to.find(':')).c_str(), &sa.sin_addr);
    const int fd = socket(AF_INET, SOCK_STREAM, 0);
    timeval two{2, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &two, sizeof two);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &two, sizeof two);
    const auto t0 = Clock::now();
    if (connect(fd, reinterpret_cast<sockaddr*>(&sa), sizeof sa) != 0) fail("connect " + to);
    proto::Bytes in{};
    if (send(fd, hello.data(), hello.size(), MSG_NOSIGNAL) != 512) fail("send HELLO");
    if (recv(fd, in.data(), in.size(), MSG_WAITALL) != 512) fail("no WELCOME");
    if (memcmp(in.data(), "DSV41ERA", 8) != 0 || proto::get<uint32_t>(in, 8) != 1) throw std::runtime_error("not a WELCOME of version 1");
    printf("%s: status %u after %.0f us: %.191s\n", to.c_str(), proto::get<uint32_t>(in, 12), us(t0, Clock::now()), reinterpret_cast<const char*>(in.data()) + 192);
    return {fd, in};
}

int main(int argc, char** argv) try {
    std::map<std::string, std::string> a{{"--rows", "4096"}, {"--queues", "16"}, {"--seconds", "2"}, {"--reads", "16"}, {"--limit-ms", "50"}};
    bool hold = false, chain = true;
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--hold") { hold = true; continue; }
        if (std::string(argv[i]) == "--single") { chain = false; continue; }
        if (i + 1 >= argc) throw std::runtime_error(std::string(argv[i]) + " needs a value");
        a[argv[i]] = argv[i + 1];
        ++i;
    }
    if (a.count("--ask")) return proto::get<uint32_t>(greet(a["--ask"], proto::encode(proto::Hello{})).second, 12) == 0 ? 0 : 4;
    const uint32_t rank = std::stoul(a.at("--rank"));
    const std::string to = a.at("--to"), ip = to.substr(0, to.find(':')), from = a.count("--from") ? a["--from"] : ip;
    const double limit_us = std::stod(a["--limit-ms"]) * 1000;
    std::vector<Table> mine;
    for (Table& t : read_tables(a.at("--tables"))) if (t.rank == rank) mine.push_back(t);

    Reader r;
    r.chain = chain;
    r.card = open_card(from);
    r.hello.rank = rank;
    r.hello.reads = std::stoul(a["--reads"]);
    r.hello.mtu = r.card.mtu;
    r.hello.gid = r.card.gid;
    for (const Table& t : mine) r.hello.tables.push_back(t.id);
    std::mt19937_64 dice{std::random_device{}()};
    const size_t nq = std::stoul(a["--queues"]);
    if (!(r.cq = ibv_create_cq(r.card.ctx, nq * 16 + 16, nullptr, nullptr, 0))) fail("completion queue");
    for (size_t i = 0; i < nq; ++i) {
        ibv_qp_init_attr init{};
        init.send_cq = init.recv_cq = r.cq;
        init.cap = {32, 1, 1, 1, 0};  // a signalled chain frees its places only when its last read is done
        init.qp_type = IBV_QPT_RC;
        ibv_qp* q = ibv_create_qp(r.card.pd, &init);
        if (!q) fail("queue");
        ibv_qp_attr at{};
        at.qp_state = IBV_QPS_INIT;
        at.port_num = r.card.port;
        if (int e = ibv_modify_qp(q, &at, IBV_QP_STATE | IBV_QP_PKEY_INDEX | IBV_QP_PORT | IBV_QP_ACCESS_FLAGS)) { errno = e; fail("INIT"); }
        r.qps.push_back(q);
        r.hello.queues.push_back({q->qp_num, static_cast<uint32_t>(dice() & 0xffffff)});
    }

    const auto [fd, in] = greet(to, proto::encode(r.hello));
    if (proto::get<uint32_t>(in, 12) != 0) return 4;
    r.fd = fd;
    r.reads = proto::get<uint32_t>(in, 28);
    if (proto::get<uint32_t>(in, 24) != nq || r.reads < 1 || r.reads > r.hello.reads) throw std::runtime_error("WELCOME: queues or reads do not fit");
    std::vector<proto::Grant> grants;
    for (size_t i = 0; i < mine.size(); ++i) {
        grants.push_back({proto::get<uint64_t>(in, 64 + 32 * i), proto::get<uint64_t>(in, 72 + 32 * i), proto::get<uint32_t>(in, 80 + 32 * i)});
        if (grants[i].length != mine[i].id.size) throw std::runtime_error("WELCOME: a table has another length");
    }
    for (size_t i = 0; i < nq; ++i) {
        ibv_qp_attr at{};
        at.qp_state = IBV_QPS_RTR;
        at.path_mtu = static_cast<ibv_mtu>(proto::get<uint32_t>(in, 48));
        at.dest_qp_num = proto::get<uint32_t>(in, 384 + 8 * i);
        at.rq_psn = proto::get<uint32_t>(in, 388 + 8 * i);
        at.max_dest_rd_atomic = 1;
        at.min_rnr_timer = 12;
        at.ah_attr.is_global = 1;
        at.ah_attr.port_num = r.card.port;
        at.ah_attr.grh.sgid_index = r.card.gid_index;
        at.ah_attr.grh.hop_limit = 64;
        memcpy(at.ah_attr.grh.dgid.raw, in.data() + 32, 16);
        if (int e = ibv_modify_qp(r.qps[i], &at, IBV_QP_STATE | IBV_QP_AV | IBV_QP_PATH_MTU | IBV_QP_DEST_QPN | IBV_QP_RQ_PSN | IBV_QP_MAX_DEST_RD_ATOMIC | IBV_QP_MIN_RNR_TIMER)) { errno = e; fail("RTR"); }
        at = {};
        at.qp_state = IBV_QPS_RTS;
        at.timeout = 10;
        at.retry_cnt = 7;
        at.rnr_retry = 7;
        at.sq_psn = r.hello.queues[i].psn;
        at.max_rd_atomic = r.reads;
        if (int e = ibv_modify_qp(r.qps[i], &at, IBV_QP_STATE | IBV_QP_TIMEOUT | IBV_QP_RETRY_CNT | IBV_QP_RNR_RETRY | IBV_QP_SQ_PSN | IBV_QP_MAX_QP_RD_ATOMIC)) { errno = e; fail("RTS"); }
    }

    constexpr size_t kPiece = 24576, kRoom = 16 << 20;
    uint8_t* room = static_cast<uint8_t*>(mmap(nullptr, kRoom, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
    ibv_mr* mr = room == MAP_FAILED ? nullptr : ibv_reg_mr(r.card.pd, room, kRoom, IBV_ACCESS_LOCAL_WRITE);
    if (!mr) fail("landing memory");
    const size_t rows = std::min<size_t>(std::stoul(a["--rows"]), kPiece);
    bool same = true;
    for (size_t i = 0; i < mine.size(); ++i) {
        const Table& t = mine[i];
        const int fd = open((a.at("--shards") + "/" + t.shard).c_str(), O_RDONLY);
        if (fd < 0) fail(t.shard);
        memset(room, 0xA5, kRoom);  // so that a byte the card did not bring is seen
        const uint64_t head[6] = {proto::kTableMagic, t.id.layer, t.id.lo, t.id.hi, t.id.total, 264};
        std::vector<uint8_t> page(4096, 0);
        memcpy(page.data(), head, sizeof head);
        r.run({{grants[i].addr, grants[i].rkey, 4096, room}}, mr, limit_us);
        size_t wrong = memcmp(room, page.data(), 4096) != 0;
        if (wrong) printf("layer %u: the header page differs\n", t.id.layer);
        std::vector<uint64_t> want{t.id.lo, t.id.hi - 1};
        while (want.size() < rows) want.push_back(t.id.lo + dice() % (t.id.hi - t.id.lo));
        memset(room, 0xA5, kRoom);
        std::vector<Read> list;
        for (size_t k = 0; k < want.size(); ++k) list.push_back({grants[i].addr + 4096 + (want[k] - t.id.lo) * 264, grants[i].rkey, 264, room + 264 * k});
        const double took = r.run(list, mr, limit_us);
        for (size_t k = 0; k < want.size(); ++k) {
            const auto w = shard_rows(fd, t.weights, 256, want[k]), s = shard_rows(fd, t.scales, 8, want[k]);
            if (memcmp(room + 264 * k, w.data(), 256) != 0 || memcmp(room + 264 * k + 256, s.data(), 8) != 0) {
                if (++wrong < 5) printf("layer %u row %lu differs from the shard\n", t.id.layer, want[k]);
            }
        }
        for (size_t k = 264 * want.size(); k < kRoom; ++k) if (room[k] != 0xA5) { ++wrong; printf("a byte beyond the rows was written\n"); break; }
        close(fd);
        printf("layer %u: header, first, last and %zu random rows: %s (%.0f us)\n", t.id.layer, want.size() - 2, wrong ? "DIFFERENT" : "equal to the shard", took);
        same &= wrong == 0;
    }
    if (!same) return 1;

    for (const size_t n : {size_t{60}, kPiece}) {
        std::vector<double> times;
        const auto end = Clock::now() + std::chrono::duration<double>(std::stod(a["--seconds"]));
        while (Clock::now() < end) {
            std::vector<Read> list;
            for (size_t k = 0; k < n; ++k) {
                const size_t i = k % mine.size();
                const proto::TableId& t = mine[i].id;
                list.push_back({grants[i].addr + 4096 + dice() % (t.hi - t.lo) * 264, grants[i].rkey, 264, room + 264 * k});
            }
            times.push_back(r.run(list, mr, limit_us));
        }
        if (times.empty()) continue;
        std::sort(times.begin(), times.end());
        const auto q = [&](double p) { return times[std::min(times.size() - 1, static_cast<size_t>(p * times.size()))]; };
        printf("%zu rows at once, %zu times: median %.1f us, 99 of 100 under %.1f, worst %.1f (%.1f Gb/s at the median)\n", n, times.size(), q(0.5), q(0.99), times.back(), n * 264 * 8 / q(0.5) / 1000);
    }
    fflush(stdout);
    if (!hold) return 0;

    std::vector<Read> list;
    for (size_t k = 0; k < 60; ++k) list.push_back({grants[k % mine.size()].addr + 4096, grants[k % mine.size()].rkey, 264, room + 264 * k});
    for (uint64_t batches = 0, second = 0;;) {
        const auto s0 = Clock::now();
        double worst = 0;
        while (us(s0, Clock::now()) < 1e6) {
            pollfd p{r.fd, POLLIN, 0};
            if (poll(&p, 1, 0) != 0) { printf("LINE ENDED after %lu batches\n", batches); return 5; }
            try { worst = std::max(worst, r.run(list, mr, limit_us)); } catch (const std::exception& e) { printf("LOST after %lu batches: %s\n", batches, e.what()); return 6; }
            ++batches;
        }
        printf("second %lu: %lu batches, worst %.1f us\n", ++second, batches, worst);
        fflush(stdout);
    }
} catch (const std::exception& e) {
    printf("FAULT: %s\n", e.what());
    return 1;
}
