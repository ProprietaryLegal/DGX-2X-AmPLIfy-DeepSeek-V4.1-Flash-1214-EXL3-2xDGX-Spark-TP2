// The handshake of engram-memory, version 1 (PROTOCOL.md): one 512-byte HELLO, one 512-byte WELCOME, little-endian, unused bytes zero.
// Bytes are read once, here, into types that hold only what the protocol allows.
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <span>
#include <string>
#include <variant>
#include <vector>

namespace proto {
static_assert(std::endian::native == std::endian::little);
constexpr size_t kMessage = 512, kPage = 4096, kWeights = 256, kScales = 8, kRecord = kWeights + kScales;
constexpr uint32_t kVersion = 1;
constexpr uint64_t kTableMagic = 0x31344E4531565344ull;  // "DSV1EN41", the packed files' first word
constexpr size_t kMaxTables = 4, kMaxQueues = 16, kMaxReads = 16;
using Bytes = std::array<uint8_t, kMessage>;
using Digest = std::array<uint8_t, 32>;
using Gid = std::array<uint8_t, 16>;

struct TableId {  // everything a client may ask about a table; equal in every field or not the same table
    uint32_t layer = 0, row_bytes = kRecord;
    uint64_t lo = 0, hi = 0, total = 0, size = 0;
    Digest sha{};
    bool operator==(const TableId&) const = default;
};
struct Queue { uint32_t qpn = 0, psn = 0; };

enum class Status : uint32_t { ready = 0, loading = 1, not_mine = 2, bad_request = 3, cannot_serve = 4 };

struct Ask {};  // "are you there"
struct Hello {
    uint32_t rank = 0, reads = 0, mtu = 0;
    Gid gid{};
    std::vector<TableId> tables;  // 1 to 4
    std::vector<Queue> queues;    // 1 to 16
};
struct Refusal { Status status; std::string why; };

struct Grant { uint64_t addr = 0, length = 0; uint32_t rkey = 0; };
struct Welcome {
    Status status = Status::cannot_serve;
    uint64_t started_ns = 0;
    uint32_t reads = 0, mtu = 0;
    Gid gid{};
    std::vector<Grant> tables;
    std::vector<Queue> queues;
    std::string text;
};

template <class T> T get(const Bytes& b, size_t at) { T v; std::memcpy(&v, b.data() + at, sizeof v); return v; }
template <class T> void put(Bytes& b, size_t at, T v) { std::memcpy(b.data() + at, &v, sizeof v); }

inline bool zero(const Bytes& b, size_t from, size_t to) {
    return std::all_of(b.begin() + from, b.begin() + to, [](uint8_t x) { return x == 0; });
}

inline std::variant<Ask, Hello, Refusal> parse_hello(const Bytes& b) {
    auto bad = [](std::string why) { return Refusal{Status::bad_request, std::move(why)}; };
    if (std::memcmp(b.data(), "DSV41ERQ", 8) != 0) return bad("not a HELLO");
    if (get<uint32_t>(b, 8) != kVersion) return bad("version " + std::to_string(get<uint32_t>(b, 8)) + ", this service speaks 1");
    const uint32_t nt = get<uint32_t>(b, 20), nq = get<uint32_t>(b, 24);
    if (nt == 0 && nq == 0) return Ask{};
    Hello h;
    h.rank = get<uint32_t>(b, 12);
    h.reads = get<uint32_t>(b, 28);
    std::memcpy(h.gid.data(), b.data() + 32, 16);
    h.mtu = get<uint32_t>(b, 48);
    if (get<uint32_t>(b, 16) != 2 || h.rank >= 2) return bad("rank and world must be 0 or 1 of 2");
    if (nt < 1 || nt > kMaxTables) return bad("1 to 4 tables");
    if (nq < 1 || nq > kMaxQueues) return bad("1 to 16 queue pairs");
    if (h.reads < 1 || h.reads > kMaxReads) return bad("1 to 16 reads in flight a queue");
    if (h.mtu < 1 || h.mtu > 5) return bad("path MTU is not an ibv_mtu");
    if (!zero(b, 52, 64) || !zero(b, 64 + 80 * nt, 384) || !zero(b, 384 + 8 * nq, kMessage)) return bad("unused bytes are not zero");
    for (size_t i = 0; i < nt; ++i) {
        const size_t at = 64 + 80 * i;
        TableId t;
        t.layer = get<uint32_t>(b, at);
        t.row_bytes = get<uint32_t>(b, at + 4);
        t.lo = get<uint64_t>(b, at + 8);
        t.hi = get<uint64_t>(b, at + 16);
        t.total = get<uint64_t>(b, at + 24);
        t.size = get<uint64_t>(b, at + 32);
        std::memcpy(t.sha.data(), b.data() + at + 40, 32);
        if (get<uint64_t>(b, at + 72) != 0) return bad("unused bytes are not zero");
        h.tables.push_back(t);
    }
    for (size_t i = 0; i < nq; ++i) {
        const Queue q{get<uint32_t>(b, 384 + 8 * i), get<uint32_t>(b, 388 + 8 * i)};
        if (q.qpn == 0 || q.qpn >> 24 || q.psn >> 24) return bad("a queue or packet number is not 24 bits");
        h.queues.push_back(q);
    }
    return h;
}

inline Bytes encode(const Hello& h) {
    Bytes b{};
    std::memcpy(b.data(), "DSV41ERQ", 8);
    put<uint32_t>(b, 8, kVersion);
    put<uint32_t>(b, 12, h.rank);
    put<uint32_t>(b, 16, 2);
    put<uint32_t>(b, 20, h.tables.size());
    put<uint32_t>(b, 24, h.queues.size());
    put<uint32_t>(b, 28, h.reads);
    std::memcpy(b.data() + 32, h.gid.data(), 16);
    put<uint32_t>(b, 48, h.mtu);
    for (size_t i = 0; i < h.tables.size(); ++i) {
        const size_t at = 64 + 80 * i;
        const TableId& t = h.tables[i];
        put<uint32_t>(b, at, t.layer);
        put<uint32_t>(b, at + 4, t.row_bytes);
        put<uint64_t>(b, at + 8, t.lo);
        put<uint64_t>(b, at + 16, t.hi);
        put<uint64_t>(b, at + 24, t.total);
        put<uint64_t>(b, at + 32, t.size);
        std::memcpy(b.data() + at + 40, t.sha.data(), 32);
    }
    for (size_t i = 0; i < h.queues.size(); ++i) {
        put<uint32_t>(b, 384 + 8 * i, h.queues[i].qpn);
        put<uint32_t>(b, 388 + 8 * i, h.queues[i].psn);
    }
    return b;
}

inline Bytes encode(const Welcome& w) {
    Bytes b{};
    std::memcpy(b.data(), "DSV41ERA", 8);
    put<uint32_t>(b, 8, kVersion);
    put<uint32_t>(b, 12, static_cast<uint32_t>(w.status));
    put<uint64_t>(b, 16, w.started_ns);
    put<uint32_t>(b, 24, w.queues.size());
    put<uint32_t>(b, 28, w.reads);
    std::memcpy(b.data() + 32, w.gid.data(), 16);
    put<uint32_t>(b, 48, w.mtu);
    for (size_t i = 0; i < w.tables.size(); ++i) {
        const size_t at = 64 + 32 * i;
        put<uint64_t>(b, at, w.tables[i].addr);
        put<uint64_t>(b, at + 8, w.tables[i].length);
        put<uint32_t>(b, at + 16, w.tables[i].rkey);
    }
    std::memcpy(b.data() + 192, w.text.data(), std::min<size_t>(w.text.size(), 191));
    for (size_t i = 0; i < w.queues.size(); ++i) {
        put<uint32_t>(b, 384 + 8 * i, w.queues[i].qpn);
        put<uint32_t>(b, 388 + 8 * i, w.queues[i].psn);
    }
    return b;
}
}  // namespace proto
