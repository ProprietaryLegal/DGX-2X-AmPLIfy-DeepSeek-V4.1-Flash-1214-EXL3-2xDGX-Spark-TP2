// The RDMA card and port that own an address, found by the RoCE v2 GID that carries it, not by name.
#pragma once
#include <arpa/inet.h>
#include <infiniband/verbs.h>
#include <cerrno>
#include <cstring>
#include <stdexcept>
#include <string>
#include "proto.h"

struct Card {
    ibv_context* ctx = nullptr;
    ibv_pd* pd = nullptr;
    uint8_t port = 0, gid_index = 0;
    proto::Gid gid{};
    uint32_t mtu = 0, max_reads = 0;  // ibv_mtu; reads in flight a queue, both ways
};

inline Card open_card(const std::string& ip) {
    auto fail = [](std::string why) { throw std::runtime_error(why + (errno ? std::string(": ") + strerror(errno) : "")); };
    Card out;
    out.gid[10] = out.gid[11] = 0xff;
    if (inet_pton(AF_INET, ip.c_str(), out.gid.data() + 12) != 1) throw std::runtime_error(ip + " is not an address");
    int n = 0;
    ibv_device** list = ibv_get_device_list(&n);
    if (!list) fail("no RDMA devices");
    for (int i = 0; i < n && !out.ctx; ++i) {
        const std::string name = ibv_get_device_name(list[i]);
        ibv_context* c = ibv_open_device(list[i]);
        ibv_device_attr d{};
        if (!c || ibv_query_device(c, &d) != 0) fail("cannot open " + name);
        for (int p = 1; p <= d.phys_port_cnt && !out.ctx; ++p) {
            ibv_port_attr pa{};
            if (ibv_query_port(c, p, &pa) != 0) fail("cannot ask " + name + " about its port");
            for (int g = 0; g < pa.gid_tbl_len; ++g) {
                ibv_gid_entry e{};
                if (ibv_query_gid_ex(c, p, g, &e, 0) != 0 || e.gid_type != IBV_GID_TYPE_ROCE_V2 || memcmp(e.gid.raw, out.gid.data(), 16) != 0) continue;
                if (pa.state != IBV_PORT_ACTIVE) throw std::runtime_error(ip + ": its port on " + name + " is " + ibv_port_state_str(pa.state));
                out.ctx = c;
                out.port = p;
                out.gid_index = g;
                out.mtu = pa.active_mtu;
                out.max_reads = std::min<uint32_t>(std::min(d.max_qp_rd_atom, d.max_qp_init_rd_atom), proto::kMaxReads);
                break;
            }
        }
        if (out.ctx != c) ibv_close_device(c);
    }
    ibv_free_device_list(list);
    if (!out.ctx) throw std::runtime_error("no RDMA card has the address " + ip);
    if (!(out.pd = ibv_alloc_pd(out.ctx))) fail(ip + ": no protection domain");
    return out;
}
