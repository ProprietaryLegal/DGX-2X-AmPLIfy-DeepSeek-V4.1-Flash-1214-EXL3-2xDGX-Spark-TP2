// engram-memory: holds both Sparks' packed Engram tables in this machine's memory and lets each Spark's network card read them by itself
// (RDMA READ). It loads, checks, registers, answers one handshake a connection and keeps the line open; no code here runs for a row.
//   engram-memory --tables tables.txt --shards DIR --serve 0=192.0.2.1 --serve 1=198.51.100.1 [--port 18611] [--limit-gib 215] [--leave-gib 100] [--jobs 4]
// Life: LOADING (answers "loading") -> READY -> stopped by SIGTERM (exit 0). Any fault on the way to READY ends the program with a reason
// (exit 1): it never serves fewer tables than it was told to, nor one whose sum is wrong. States of a connection: see Client.
#include <fcntl.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/eventfd.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <thread>
#include "card.h"
#include "tables.h"

extern "C" {  // libcrypto.so.3; declared here so that its headers are not needed
void* EVP_MD_CTX_new();
void EVP_MD_CTX_free(void*);
const void* EVP_sha256();
int EVP_DigestInit_ex(void*, const void*, void*);
int EVP_DigestUpdate(void*, const void*, size_t);
int EVP_DigestFinal_ex(void*, unsigned char*, unsigned int*);
}

namespace {
constexpr size_t kHuge = 2u << 20, kDirect = 4096, kRows = 65536;  // rows read and checked at a time: 16 MiB of weights
constexpr double kGiB = 1073741824.0;
constexpr int kHelloMs = 2000;
constexpr size_t kMaxClients = 16;  // a link; a Spark uses one, two while it restarts

void say(const char* f, ...) __attribute__((format(printf, 1, 2)));
void say(const char* f, ...) {
    char line[1024];
    va_list ap;
    va_start(ap, f);
    vsnprintf(line, sizeof line, f, ap);
    va_end(ap);
    fprintf(stderr, "engram-memory: %s\n", line);
}
[[noreturn]] void die(const char* f, ...) __attribute__((format(printf, 1, 2)));
void die(const char* f, ...) {
    char line[1024];
    va_list ap;
    va_start(ap, f);
    vsnprintf(line, sizeof line, f, ap);
    va_end(ap);
    fprintf(stderr, "engram-memory: FATAL: %s\n", line);
    _exit(1);  // from any thread: the kernel closes the sockets and frees the memory
}

uint64_t meminfo(const char* key) {  // bytes
    std::ifstream f("/proc/meminfo");
    for (std::string k, unit; f >> k;) {
        uint64_t v = 0;
        f >> v;
        std::getline(f, unit);
        if (k == std::string(key) + ":") return v * 1024;
    }
    die("/proc/meminfo has no %s", key);
}

struct Sha {
    void* c = EVP_MD_CTX_new();
    Sha() { if (!c || EVP_DigestInit_ex(c, EVP_sha256(), nullptr) != 1) die("sha256 does not start"); }
    ~Sha() { EVP_MD_CTX_free(c); }
    void add(const void* p, size_t n) { if (EVP_DigestUpdate(c, p, n) != 1) die("sha256 failed"); }
    proto::Digest end() {
        proto::Digest d;
        unsigned n = 0;
        if (EVP_DigestFinal_ex(c, d.data(), &n) != 1 || n != d.size()) die("sha256 failed");
        return d;
    }
};

struct Args {
    std::string tables, shards;
    std::map<uint32_t, std::string> serve;  // rank -> address of its link
    uint16_t port = 18611;
    double limit_gib = 215, leave_gib = 100;
    unsigned jobs = 4;
};

/// One table in memory: anonymous, 2 MiB aligned at both ends, exactly the packed file's bytes in its first `size` bytes.
struct Block {
    Table t;
    uint8_t* mem = nullptr;
    size_t span = 0;  // size rounded up to 2 MiB: the card takes one page size for a whole registration
    ibv_mr* mr = nullptr;
};

size_t round_up(size_t n, size_t to) { return (n + to - 1) / to * to; }

/// The bytes [at, at + n) of a file past the page cache; `buf` has room for n + 2 * kDirect and is aligned. Where they begin in it.
const uint8_t* read_direct(int fd, const std::string& what, uint64_t at, size_t n, uint8_t* buf) {
    const uint64_t from = at / kDirect * kDirect;
    const size_t skip = at - from, ask = round_up(skip + n, kDirect);
    for (size_t got = 0; got < skip + n;) {
        const ssize_t k = pread(fd, buf + got, ask - got, from + got);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) die("%s: reading %zu bytes at %lu: %s", what.c_str(), n, at, k < 0 ? strerror(errno) : "the file ends too early");
        got += k;
    }
    return buf + skip;
}

struct Buffer {
    size_t n;
    uint8_t* p;
    explicit Buffer(size_t want) : n(round_up(want, kDirect) + 2 * kDirect), p(static_cast<uint8_t*>(aligned_alloc(kDirect, n))) { if (!p) die("no memory for a buffer of %zu bytes", n); }
    ~Buffer() { free(p); }
};

/// Fill the block from the raw shard, summing what stands in memory, and compare the sum. `left`: bytes all blocks still have to touch.
void load(Block& b, const Args& a, std::atomic<uint64_t>& left) {
    const auto t0 = std::chrono::steady_clock::now();
    const proto::TableId& id = b.t.id;
    const std::string path = a.shards + "/" + b.t.shard;
    const int fd = open(path.c_str(), O_RDONLY | O_CLOEXEC | O_DIRECT);
    struct stat st;
    if (fd < 0 || fstat(fd, &st) != 0) die("%s: %s", path.c_str(), strerror(errno));
    if (b.t.weights + proto::kWeights * id.total > static_cast<uint64_t>(st.st_size) || b.t.scales + proto::kScales * id.total > static_cast<uint64_t>(st.st_size))
        die("%s: %s does not fit in this file", path.c_str(), b.t.name().c_str());
    Buffer wb(kRows * proto::kWeights), sb(kRows * proto::kScales);
    Sha sum;
    const uint64_t head[6] = {proto::kTableMagic, id.layer, id.lo, id.hi, id.total, proto::kRecord};
    memcpy(b.mem, head, sizeof head);  // the rest of the page is zero: fresh anonymous memory
    sum.add(b.mem, proto::kPage);
    uint8_t* out = b.mem + proto::kPage;
    uint64_t since = 0;
    for (uint64_t row = id.lo; row < id.hi;) {
        const size_t n = std::min<uint64_t>(kRows, id.hi - row);
        const uint8_t* w = read_direct(fd, path, b.t.weights + proto::kWeights * row, n * proto::kWeights, wb.p);
        const uint8_t* s = read_direct(fd, path, b.t.scales + proto::kScales * row, n * proto::kScales, sb.p);
        for (size_t i = 0; i < n; ++i) {
            memcpy(out + i * proto::kRecord, w + i * proto::kWeights, proto::kWeights);
            memcpy(out + i * proto::kRecord + proto::kWeights, s + i * proto::kScales, proto::kScales);
        }
        sum.add(out, n * proto::kRecord);
        out += n * proto::kRecord;
        row += n;
        since += n * proto::kRecord;
        left -= n * proto::kRecord;
        if (since >= (1u << 30)) {  // others share this machine: look again after every GiB
            since = 0;
            const double avail = meminfo("MemAvailable") / kGiB, still = left.load() / kGiB;
            if (avail - still < a.leave_gib) die("stopped while loading: %.0f GiB available, %.0f still to fill, and %.0f must stay free for others", avail, still, a.leave_gib);
        }
    }
    close(fd);
    const proto::Digest got = sum.end();
    if (got != id.sha) die("%s is not the Sparks' table: sha256 %s, expected %s", b.t.name().c_str(), hex_of(got).c_str(), hex_of(id.sha).c_str());
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    say("%s: rows %lu to %lu, %.1f GiB, sha256 equal to the Spark's file, %.0f s", b.t.name().c_str(), id.lo, id.hi, id.size / kGiB, sec);
}

uint64_t huge_bytes(const Block& b) {  // how much of the block stands in 2 MiB pages
    std::ifstream f("/proc/self/smaps");
    uint64_t sum = 0;
    bool in = false;
    for (std::string line; std::getline(f, line);) {
        unsigned long from, to;
        char perm[8];
        if (sscanf(line.c_str(), "%lx-%lx %7s", &from, &to, perm) == 3) in = from < reinterpret_cast<uintptr_t>(b.mem) + b.span && to > reinterpret_cast<uintptr_t>(b.mem);
        else if (in && line.rfind("AnonHugePages:", 0) == 0) sum += strtoull(line.c_str() + 14, nullptr, 10) * 1024;
    }
    return sum;
}

/// One rank's link: the card that owns its address, and that rank's tables registered on it.
struct Link : Card {
    uint32_t rank = 0;
    std::string ip;
    int listener = -1;
    std::vector<Block*> blocks;
    std::atomic<int> clients{0};
};

void listen_on(Link& l, uint16_t port) {
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    inet_pton(AF_INET, l.ip.c_str(), &a.sin_addr);
    const int on = 1;
    l.listener = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);  // a caller may give up between poll and accept
    if (l.listener < 0 || setsockopt(l.listener, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on) != 0 || bind(l.listener, reinterpret_cast<sockaddr*>(&a), sizeof a) != 0 || listen(l.listener, 16) != 0)
        die("cannot listen on %s:%u: %s", l.ip.c_str(), port, strerror(errno));
}

struct Service {
    enum class Phase { loading, ready };
    std::atomic<Phase> phase{Phase::loading};
    int stop = eventfd(0, EFD_CLOEXEC);  // readable from the moment the service ends; nobody reads it
    uint64_t started_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
    std::string held = "loading";  // written before phase becomes ready, read after
};

/// One connection. WAITING for its HELLO (2 s) -> ANSWERED and closed (a question, a refusal), or CONNECTED (queues made, WELCOME sent) until its
/// socket ends or the service stops -> queues destroyed. This thread owns the socket and the queues.
class Client {
    Service& s;
    Link& l;
    int fd;
    std::string who;
    ibv_cq* cq = nullptr;
    std::vector<ibv_qp*> qps;

public:
    Client(Service& s_, Link& l_, int fd_, std::string who_) : s(s_), l(l_), fd(fd_), who(std::move(who_)) { ++l.clients; }
    ~Client() {
        shutdown(fd, SHUT_RDWR);  // first, so that the Spark learns it from the closed line and not from a failed read
        for (ibv_qp* q : qps) if (ibv_destroy_qp(q) != 0) die("cannot destroy a queue: %s", strerror(errno));
        if (cq && ibv_destroy_cq(cq) != 0) die("cannot destroy a completion queue: %s", strerror(errno));
        close(fd);
        --l.clients;
    }
    Client(const Client&) = delete;

    void run() {
        proto::Bytes b;
        if (const char* why = hear(b)) return say("rank %u, %s: closed, %s", l.rank, who.c_str(), why);
        auto asked = proto::parse_hello(b);
        if (auto* h = std::get_if<proto::Hello>(&asked)) {
            proto::Welcome w = connect(*h);
            const bool up = w.status == proto::Status::ready;
            say("rank %u, %s: %s", l.rank, who.c_str(), up ? ("connected, " + std::to_string(w.tables.size()) + " tables, " + std::to_string(w.queues.size()) + " queues of " + std::to_string(w.reads) + " reads").c_str() : ("refused: " + w.text).c_str());
            if (tell(w) && up) stay();
        } else if (auto* r = std::get_if<proto::Refusal>(&asked)) {
            say("rank %u, %s: refused: %s", l.rank, who.c_str(), r->why.c_str());
            tell(answer(r->status, r->why));
        } else {
            const bool up = s.phase == Service::Phase::ready;
            tell(answer(up ? proto::Status::ready : proto::Status::loading, up ? s.held + ", " + std::to_string(l.clients - 1) + " connected here" : "loading"));
        }
    }

private:
    proto::Welcome answer(proto::Status st, std::string text) const {
        proto::Welcome w;
        w.status = st;
        w.started_ns = s.started_ns;
        w.text = std::move(text);
        return w;
    }

    const char* hear(proto::Bytes& b) {  // null: all 512 bytes are here
        const auto end = std::chrono::steady_clock::now() + std::chrono::milliseconds(kHelloMs);
        for (size_t got = 0; got < b.size();) {
            const auto left = std::chrono::duration_cast<std::chrono::milliseconds>(end - std::chrono::steady_clock::now()).count();
            pollfd p[2] = {{fd, POLLIN, 0}, {s.stop, POLLIN, 0}};
            const int n = left > 0 ? poll(p, 2, left) : 0;
            if (n < 0 && errno == EINTR) continue;
            if (n == 0) return "no HELLO within 2 s";
            if (n < 0 || p[1].revents) return "the service is stopping";
            const ssize_t k = recv(fd, b.data() + got, b.size() - got, 0);
            if (k <= 0) return "it hung up before its HELLO was complete";
            got += k;
        }
        return nullptr;
    }

    bool tell(const proto::Welcome& w) {
        const proto::Bytes b = proto::encode(w);
        if (send(fd, b.data(), b.size(), MSG_NOSIGNAL) == static_cast<ssize_t>(b.size())) return true;  // an empty socket takes 512 bytes at once
        say("rank %u, %s: closed, it did not take the answer", l.rank, who.c_str());
        return false;
    }

    proto::Welcome connect(const proto::Hello& h) {
        using proto::Status;
        if (s.phase != Service::Phase::ready) return answer(Status::loading, "loading");
        if (h.rank != l.rank) return answer(Status::not_mine, "this link serves rank " + std::to_string(l.rank) + ", not " + std::to_string(h.rank));
        proto::Welcome w = answer(Status::ready, s.held);
        for (const proto::TableId& want : h.tables) {
            const Block* found = nullptr;
            for (const Block* b : l.blocks) if (b->t.id == want) found = b;
            if (!found) return answer(Status::not_mine, "layer " + std::to_string(want.layer) + " rows " + std::to_string(want.lo) + " to " + std::to_string(want.hi) + " with sha256 " + hex_of(want.sha).substr(0, 16) + "... is not a table held here");
            w.tables.push_back({reinterpret_cast<uint64_t>(found->mem), want.size, found->mr->rkey});
        }
        w.reads = std::min(h.reads, l.max_reads);
        w.mtu = std::min(h.mtu, l.mtu);
        w.gid = l.gid;
        if (!(cq = ibv_create_cq(l.ctx, 1, nullptr, nullptr, 0))) return answer(Status::cannot_serve, std::string("no completion queue: ") + strerror(errno));
        static thread_local std::mt19937 dice{std::random_device{}()};
        for (const proto::Queue& theirs : h.queues) {
            ibv_qp_init_attr init{};
            init.send_cq = init.recv_cq = cq;
            init.cap = {1, 1, 1, 1, 0};
            init.qp_type = IBV_QPT_RC;
            ibv_qp* q = ibv_create_qp(l.pd, &init);
            if (!q) return answer(Status::cannot_serve, std::string("no queue: ") + strerror(errno));
            qps.push_back(q);
            const proto::Queue mine{q->qp_num, static_cast<uint32_t>(dice() & 0xffffff)};
            ibv_qp_attr a{};
            a.qp_state = IBV_QPS_INIT;
            a.port_num = l.port;
            a.qp_access_flags = IBV_ACCESS_REMOTE_READ;
            if (int e = ibv_modify_qp(q, &a, IBV_QP_STATE | IBV_QP_PKEY_INDEX | IBV_QP_PORT | IBV_QP_ACCESS_FLAGS)) return answer(Status::cannot_serve, std::string("queue to INIT: ") + strerror(e));
            a = {};
            a.qp_state = IBV_QPS_RTR;
            a.path_mtu = static_cast<ibv_mtu>(w.mtu);
            a.dest_qp_num = theirs.qpn;
            a.rq_psn = theirs.psn;
            a.max_dest_rd_atomic = w.reads;
            a.min_rnr_timer = 12;
            a.ah_attr.is_global = 1;
            a.ah_attr.port_num = l.port;
            a.ah_attr.grh.sgid_index = l.gid_index;
            a.ah_attr.grh.hop_limit = 64;
            memcpy(a.ah_attr.grh.dgid.raw, h.gid.data(), 16);
            if (int e = ibv_modify_qp(q, &a, IBV_QP_STATE | IBV_QP_AV | IBV_QP_PATH_MTU | IBV_QP_DEST_QPN | IBV_QP_RQ_PSN | IBV_QP_MAX_DEST_RD_ATOMIC | IBV_QP_MIN_RNR_TIMER)) return answer(Status::cannot_serve, std::string("queue to RTR: ") + strerror(e));
            w.queues.push_back(mine);
        }
        return w;
    }

    void stay() {
        const int on = 1, idle = 10, every = 2, times = 3;  // a Spark that vanished without closing is noticed after 16 s
        if (setsockopt(fd, SOL_SOCKET, SO_KEEPALIVE, &on, sizeof on) || setsockopt(fd, IPPROTO_TCP, TCP_KEEPIDLE, &idle, sizeof idle) || setsockopt(fd, IPPROTO_TCP, TCP_KEEPINTVL, &every, sizeof every) || setsockopt(fd, IPPROTO_TCP, TCP_KEEPCNT, &times, sizeof times))
            die("TCP keep-alive: %s", strerror(errno));
        for (;;) {
            pollfd p[2] = {{fd, POLLIN, 0}, {s.stop, POLLIN, 0}};
            if (poll(p, 2, -1) < 0) { if (errno == EINTR) continue; die("poll: %s", strerror(errno)); }
            if (p[1].revents) return say("rank %u, %s: closed, the service is stopping", l.rank, who.c_str());
            char c;
            const ssize_t k = recv(fd, &c, 1, 0);
            if (k > 0) return say("rank %u, %s: closed, it sent something after its HELLO", l.rank, who.c_str());
            return say("rank %u, %s: gone (%s)", l.rank, who.c_str(), k == 0 ? "it closed the line" : strerror(errno));
        }
    }
};

/// What accept says when only the caller is at fault: it hung up, or its network failed before it was taken (accept(2), Error handling).
bool gone_before_accept(int e) {
    switch (e) {
        case EAGAIN: case EINTR: case ECONNABORTED: case ENETDOWN: case EPROTO: case ENOPROTOOPT: case EHOSTDOWN: case ENONET: case EHOSTUNREACH: case EOPNOTSUPP: case ENETUNREACH: return true;
        default: return false;
    }
}

void accept_on(Service& s, Link& l) {
    struct Worker { std::atomic<bool> done{false}; std::thread t; };
    std::list<Worker> workers;
    for (;;) {
        pollfd p[2] = {{l.listener, POLLIN, 0}, {s.stop, POLLIN, 0}};
        if (poll(p, 2, -1) < 0) { if (errno == EINTR) continue; die("poll: %s", strerror(errno)); }
        for (auto w = workers.begin(); w != workers.end();) if (w->done) { w->t.join(); w = workers.erase(w); } else ++w;
        if (p[1].revents) break;
        sockaddr_in from{};
        socklen_t n = sizeof from;
        const int fd = accept4(l.listener, reinterpret_cast<sockaddr*>(&from), &n, SOCK_CLOEXEC);
        if (fd < 0) {
            if (gone_before_accept(errno)) continue;
            die("accept on %s: %s", l.ip.c_str(), strerror(errno));
        }
        char ip[INET_ADDRSTRLEN];
        inet_ntop(AF_INET, &from.sin_addr, ip, sizeof ip);
        const std::string who = std::string(ip) + ":" + std::to_string(ntohs(from.sin_port));
        if (workers.size() >= kMaxClients) { say("rank %u, %s: closed, %zu are connected already", l.rank, who.c_str(), workers.size()); close(fd); continue; }
        Worker& w = workers.emplace_back();
        w.t = std::thread([&s, &l, fd, who, &w] { Client(s, l, fd, who).run(); w.done = true; });
    }
    for (Worker& w : workers) w.t.join();
    close(l.listener);
}

/// What the card itself reports (a port going down, a fault). Only a dead card ends the service; the Sparks notice the rest by themselves.
void watch_card(Service& s, Link& l) {
    for (;;) {
        pollfd p[2] = {{l.ctx->async_fd, POLLIN, 0}, {s.stop, POLLIN, 0}};
        if (poll(p, 2, -1) < 0) { if (errno == EINTR) continue; die("poll: %s", strerror(errno)); }
        if (p[1].revents) return;
        ibv_async_event e;
        if (ibv_get_async_event(l.ctx, &e) != 0) die("card of %s: %s", l.ip.c_str(), strerror(errno));
        const ibv_event_type type = e.event_type;
        ibv_ack_async_event(&e);
        if (type == IBV_EVENT_COMM_EST) continue;  // the first packet on a new queue: said for each of the sixteen
        say("card of rank %u: %s", l.rank, ibv_event_type_str(type));
        if (type == IBV_EVENT_DEVICE_FATAL) die("the card of rank %u failed", l.rank);
    }
}

void notify(const std::string& text) {  // systemd's Type=notify; without it, nothing
    const char* path = getenv("NOTIFY_SOCKET");
    if (!path) return;
    sockaddr_un a{};
    a.sun_family = AF_UNIX;
    const size_t n = strlen(path);
    if (n >= sizeof a.sun_path) die("NOTIFY_SOCKET is too long");
    memcpy(a.sun_path, path, n);
    if (path[0] == '@') a.sun_path[0] = 0;
    const int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0 || sendto(fd, text.data(), text.size(), MSG_NOSIGNAL, reinterpret_cast<sockaddr*>(&a), offsetof(sockaddr_un, sun_path) + n) < 0) die("systemd does not listen: %s", strerror(errno));
    close(fd);
}

Args parse(int n, char** v) {
    Args a;
    for (int i = 1; i < n; i += 2) {
        const std::string k = v[i];
        if (i + 1 >= n) die("%s needs a value", k.c_str());
        const std::string x = v[i + 1];
        if (k == "--tables") a.tables = x;
        else if (k == "--shards") a.shards = x;
        else if (k == "--serve" && x.size() > 2 && (x[0] == '0' || x[0] == '1') && x[1] == '=') a.serve[x[0] - '0'] = x.substr(2);
        else if (k == "--port") a.port = std::stoul(x);
        else if (k == "--limit-gib") a.limit_gib = std::stod(x);
        else if (k == "--leave-gib") a.leave_gib = std::stod(x);
        else if (k == "--jobs") a.jobs = std::stoul(x);
        else die("unknown argument %s %s", k.c_str(), x.c_str());
    }
    if (a.tables.empty() || a.shards.empty() || a.serve.empty() || a.port == 0 || a.jobs < 1 || a.jobs > 16) die("needed: --tables FILE --shards DIR --serve RANK=ADDRESS");
    return a;
}
}  // namespace

int main(int argc, char** argv) try {
    sigset_t sigs;
    sigemptyset(&sigs);
    sigaddset(&sigs, SIGTERM);
    sigaddset(&sigs, SIGINT);
    sigprocmask(SIG_BLOCK, &sigs, nullptr);  // before any thread, so that only the wait at the end sees them
    const Args a = parse(argc, argv);

    std::vector<Block> blocks;
    size_t need = 0;
    for (Table& t : read_tables(a.tables)) {
        if (!a.serve.count(t.rank)) die("%s has no --serve for its rank", t.name().c_str());
        Block b;
        b.span = round_up(t.id.size, kHuge);
        b.t = std::move(t);
        need += b.span;
        blocks.push_back(std::move(b));
    }
    const double avail = meminfo("MemAvailable") / kGiB;
    rlimit lock{};
    getrlimit(RLIMIT_MEMLOCK, &lock);
    if (need / kGiB > a.limit_gib) die("the tables need %.1f GiB, the limit is %.0f", need / kGiB, a.limit_gib);
    if (avail - need / kGiB < a.leave_gib) die("%.0f GiB available, %.1f needed: less than %.0f would be left for others", avail, need / kGiB, a.leave_gib);
    if (lock.rlim_cur != RLIM_INFINITY && lock.rlim_cur < need) die("may lock %.1f GiB of memory, %.1f needed: LimitMEMLOCK=infinity in a system unit", lock.rlim_cur / kGiB, need / kGiB);

    Service s;
    std::list<Link> links;
    for (const auto& [rank, ip] : a.serve) {
        Link& l = links.emplace_back();
        l.rank = rank;
        l.ip = ip;
        for (Block& b : blocks) if (b.t.rank == rank) l.blocks.push_back(&b);
        if (l.blocks.empty()) die("no table for rank %u", rank);
        static_cast<Card&>(l) = open_card(ip);
        say("rank %u: %s is %s port %u, GID %u, MTU %d, %u reads in flight a queue", rank, ip.c_str(), ibv_get_device_name(l.ctx->device), l.port, l.gid_index, 128 << l.mtu, l.max_reads);
        listen_on(l, a.port);
    }
    std::vector<std::thread> threads;
    for (Link& l : links) {
        threads.emplace_back(accept_on, std::ref(s), std::ref(l));
        threads.emplace_back(watch_card, std::ref(s), std::ref(l));
    }
    std::thread([&] {  // a stop while loading: nothing to put in order yet
        int sig = 0;
        sigwait(&sigs, &sig);
        if (s.phase != Service::Phase::ready) { say("stopped while loading"); _exit(0); }
        const uint64_t one = 1;
        if (write(s.stop, &one, sizeof one) != sizeof one) die("eventfd: %s", strerror(errno));
    }).detach();

    say("loading %zu tables, %.1f GiB, from %s; %.0f GiB available", blocks.size(), need / kGiB, a.shards.c_str(), avail);
    for (Block& b : blocks) {
        uint8_t* raw = static_cast<uint8_t*>(mmap(nullptr, b.span + kHuge, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0));
        if (raw == MAP_FAILED) die("no address space for %s: %s", b.t.name().c_str(), strerror(errno));
        b.mem = reinterpret_cast<uint8_t*>(round_up(reinterpret_cast<uintptr_t>(raw), kHuge));
        if (madvise(b.mem, b.span, MADV_HUGEPAGE) != 0) die("no 2 MiB pages for %s: %s", b.t.name().c_str(), strerror(errno));
    }
    std::atomic<uint64_t> left{need};
    std::atomic<size_t> next{0};
    std::vector<std::thread> loaders;
    for (unsigned j = 0; j < std::min<size_t>(a.jobs, blocks.size()); ++j) loaders.emplace_back([&] { for (size_t i; (i = next++) < blocks.size();) load(blocks[i], a, left); });
    for (std::thread& t : loaders) t.join();

    uint64_t huge = 0, bytes = 0;
    for (Block& b : blocks) {
        memset(b.mem + b.t.id.size, 0, b.span - b.t.id.size);  // the tail is there too, in the same large pages
        const uint64_t h = huge_bytes(b);
        huge += h;
        bytes += b.t.id.size;
        say("%s: %.1f of %.1f GiB in 2 MiB pages", b.t.name().c_str(), h / kGiB, b.span / kGiB);
        if (mprotect(b.mem, b.span, PROT_READ) != 0) die("%s cannot be made read-only: %s", b.t.name().c_str(), strerror(errno));
    }
    if (huge < need) say("WARNING: %.1f GiB stand in small pages; the card may need many more page entries and read slower", (need - huge) / kGiB);
    for (Link& l : links) for (Block* b : l.blocks) {
        const auto t0 = std::chrono::steady_clock::now();
        if (!(b->mr = ibv_reg_mr(l.pd, b->mem, b->span, IBV_ACCESS_REMOTE_READ))) die("%s: the card refuses the memory: %s", b->t.name().c_str(), strerror(errno));
        say("%s: registered on %s in %.1f s", b->t.name().c_str(), l.ip.c_str(), std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
    }
    char text[160];
    snprintf(text, sizeof text, "%zu tables, %.1f GiB, sha256 checked, %.1f %% in 2 MiB pages", blocks.size(), bytes / kGiB, 100.0 * huge / need);
    s.held = text;
    s.phase = Service::Phase::ready;
    say("READY: %s", text);
    notify(std::string("READY=1\nSTATUS=") + text);

    for (std::thread& t : threads) t.join();  // until the stop
    for (Block& b : blocks) if (int e = ibv_dereg_mr(b.mr)) die("%s: %s", b.t.name().c_str(), strerror(e));
    for (Link& l : links) { ibv_dealloc_pd(l.pd); ibv_close_device(l.ctx); }
    say("stopped");
    return 0;
} catch (const std::exception& e) {
    die("%s", e.what());
}
