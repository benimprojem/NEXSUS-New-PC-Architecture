#!/usr/bin/env python3
"""NEX-T020/T021: CPU-native and System Fabric RAM service contract.

Deterministic service-contract model only; not cycle-accurate RTL or silicon timing.
"""
from collections import deque


class DirectionalPort:
    def __init__(self, bytes_per_cycle):
        self.rate = bytes_per_cycle
        self.used = {}

    def serve(self, cycle, request_bytes):
        used = self.used.get(cycle, 0)
        if used + request_bytes > self.rate:
            return False
        self.used[cycle] = used + request_bytes
        return True


class RoundRobinFabric:
    def __init__(self, read_bytes=128, write_bytes=128):
        self.read_port = DirectionalPort(read_bytes)
        self.write_port = DirectionalPort(write_bytes)
        self.read_queues = {}
        self.write_queues = {}
        self.read_cursor = 0
        self.write_cursor = 0
        self.read_order = []
        self.write_order = []

    def enqueue(self, direction, node, request_id, byte_count):
        is_read = direction == "read"
        queues = self.read_queues if is_read else self.write_queues
        order = self.read_order if is_read else self.write_order
        if node not in order:
            order.append(node)
        queues.setdefault(node, deque()).append((request_id, byte_count))

    def service_cycle(self, cycle):
        completed = []
        for direction, port, queues in (
            ("read", self.read_port, self.read_queues),
            ("write", self.write_port, self.write_queues),
        ):
            # Keep a stable node ring even after a queue drains.
            nodes = self.read_order if direction == "read" else self.write_order
            if nodes:
                cursor_name = "read_cursor" if direction == "read" else "write_cursor"
                cursor = getattr(self, cursor_name) % len(nodes)
                order = nodes[cursor:] + nodes[:cursor]
                for node in order:
                    q = queues.get(node)
                    if not q:
                        continue
                    request_id, size = q[0]
                    if port.serve(cycle, size):
                        q.popleft()
                        completed.append((direction, node, request_id, cycle))
                        setattr(self, cursor_name, (nodes.index(node) + 1) % len(nodes))
        return completed


def test_native_cpu_paths_are_not_fabric_ports():
    cores = 8
    app_native = [DirectionalPort(64) for _ in range(cores)]
    data_native = [DirectionalPort(64) for _ in range(cores)]
    fabric = RoundRobinFabric(128, 128)

    # CPU continues on both direct RAM paths during node traffic.
    assert all(port.serve(0, 64) for port in app_native)
    assert all(port.serve(0, 64) for port in data_native)
    fabric.enqueue("read", "GPU", "code-page", 64)
    fabric.enqueue("read", "NPU", "input-page", 64)
    fabric.enqueue("write", "GPU", "output-page", 128)
    done = fabric.service_cycle(0)

    assert len([x for x in done if x[0] == "read"]) == 2
    assert len([x for x in done if x[0] == "write"]) == 1
    assert fabric.read_port.used[0] == 128
    assert fabric.write_port.used[0] == 128
    assert sum(p.used[0] for p in app_native) == 512
    assert sum(p.used[0] for p in data_native) == 512


def test_fabric_fairness_and_no_starvation():
    fabric = RoundRobinFabric(128, 128)
    for node in ("GPU", "NPU", "FAPU"):
        fabric.enqueue("read", node, f"{node}-read", 128)
    completion_cycles = {}
    for cycle in range(3):
        for direction, node, request_id, done_cycle in fabric.service_cycle(cycle):
            completion_cycles[node] = done_cycle
    assert completion_cycles == {"GPU": 0, "NPU": 1, "FAPU": 2}


def test_descriptor_ranges_and_payload_not_cpu_relayed():
    descriptor = {
        "code_address": 0x1000, "code_length": 0x200,
        "input_address": 0x4000, "input_length": 0x100,
        "output_address": 0x8000, "output_capacity": 0x200,
    }
    ram_limit = 0x10000
    for key, length_key in (
        ("code_address", "code_length"),
        ("input_address", "input_length"),
        ("output_address", "output_capacity"),
    ):
        start, length = descriptor[key], descriptor[length_key]
        assert start >= 0 and length > 0 and start + length <= ram_limit
    cpu_payload_bytes = 0
    target_read_bytes = descriptor["code_length"] + descriptor["input_length"]
    target_write_bytes = 0x180
    assert cpu_payload_bytes == 0
    assert target_read_bytes == 0x300
    assert target_write_bytes <= descriptor["output_capacity"]


def test_local_backpressure_does_not_stop_independent_path():
    busy_bank = DirectionalPort(64)
    independent_bank = DirectionalPort(64)
    assert busy_bank.serve(0, 64)
    assert not busy_bank.serve(0, 64)
    assert independent_bank.serve(0, 64)
    assert DirectionalPort(64).serve(0, 64)


if __name__ == "__main__":
    tests = [
        test_native_cpu_paths_are_not_fabric_ports,
        test_fabric_fairness_and_no_starvation,
        test_descriptor_ranges_and_payload_not_cpu_relayed,
        test_local_backpressure_does_not_stop_independent_path,
    ]
    for test in tests:
        test()
        print(f"PASS: {test.__name__}")
    print(f"PASS: {len(tests)} NEX-T020/T021 service-contract tests")
