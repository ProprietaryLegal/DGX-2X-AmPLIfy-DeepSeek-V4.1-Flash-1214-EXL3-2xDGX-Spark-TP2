// tables.txt: one line a table, written by mk_tables.py from both Sparks' engram-manifest.json.
//   rank layer lo hi total size sha256 shard weight-offset scale-offset        (# starts a comment)
#pragma once
#include <fstream>
#include <sstream>
#include <stdexcept>
#include "proto.h"

struct Table {
    uint32_t rank = 0;
    proto::TableId id;
    std::string shard;             // file name
    uint64_t weights = 0, scales = 0;  // where row 0 of each tensor lies in the shard
    std::string name() const { return "layer " + std::to_string(id.layer) + " rank " + std::to_string(rank); }
};

inline proto::Digest digest_of(const std::string& hex) {
    proto::Digest d{};
    if (hex.size() != 64 || hex.find_first_not_of("0123456789abcdef") != std::string::npos) throw std::runtime_error("not a sha256: " + hex);
    for (size_t i = 0; i < 32; ++i) d[i] = std::stoul(hex.substr(2 * i, 2), nullptr, 16);
    return d;
}
inline std::string hex_of(const proto::Digest& d) {
    static const char* x = "0123456789abcdef";
    std::string s;
    for (uint8_t b : d) { s += x[b >> 4]; s += x[b & 15]; }
    return s;
}

inline std::vector<Table> read_tables(const std::string& path) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("cannot read " + path);
    std::vector<Table> out;
    for (std::string line; std::getline(f, line);) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream in(line);
        Table t;
        std::string sha, rest;
        if (!(in >> t.rank >> t.id.layer >> t.id.lo >> t.id.hi >> t.id.total >> t.id.size >> sha >> t.shard >> t.weights >> t.scales) || in >> rest)
            throw std::runtime_error(path + ": not ten fields: " + line);
        t.id.sha = digest_of(sha);
        if (t.rank > 1 || t.id.lo >= t.id.hi || t.id.hi > t.id.total || t.id.size != proto::kPage + (t.id.hi - t.id.lo) * proto::kRecord || t.shard.find('/') != std::string::npos)
            throw std::runtime_error(path + ": fields do not fit each other: " + line);
        out.push_back(t);
    }
    if (out.empty() || out.size() > 2 * proto::kMaxTables) throw std::runtime_error(path + ": no table, or more than eight");
    return out;
}
