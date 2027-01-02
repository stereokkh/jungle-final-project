"""atst_light.onnx를 만든다. 이미 만든 파일이 옆에 있어서 평소에는 쓸 일이 없다.

python make_light.py <atst_w8.onnx> <atst_light.onnx>    onnx를 따로 설치해야 한다

atst_w8.onnx는 숫자를 1바이트로 담아 두고 곱할 때마다 4바이트로 되돌린다. 되돌리지 않고 1바이트끼리 곱하게 바꾼다.
숫자(87MB)는 옮겨 담지 않고 atst_w8.onnx의 몇 번째 바이트인지만 적는다.
"""

import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

node = helper.make_node


def main(source: Path, out: Path) -> None:
    raw, model = source.read_bytes(), onnx.load(source)
    graph = model.graph
    stored = {i.name: i for i in graph.initializer}
    maker = {o: n for n in graph.node for o in n.output}
    fixed = {n.output[0]: numpy_helper.to_array(n.attribute[0].t) for n in graph.node if n.op_type == "Constant" and n.attribute[0].name == "value"}
    value = lambda x: numpy_helper.to_array(stored[x]) if x in stored else fixed[x]  # noqa: E731
    nodes, scales, count = [], [], 0
    for n in graph.node:  # 숫자 → Cast → Mul(배율) → (Transpose) → MatMul을 찾는다
        weight = maker.get(n.input[1]) if n.op_type == "MatMul" else None
        turned = weight is not None and weight.op_type == "Transpose"
        mul = maker.get(weight.input[0]) if turned else weight
        cast = scale = None
        if mul is not None and mul.op_type == "Mul":
            cast = next((maker[x] for x in mul.input if x in maker and maker[x].op_type == "Cast" and maker[x].input[0] in stored), None)
            scale = next((x for x in mul.input if x in stored or x in fixed), None)
        if cast is None or scale is None:
            nodes.append(n)
            continue
        k, name, size = f"q8_{count}", cast.input[0], value(scale)
        count += 1
        assert value(name).dtype == np.int8 and (size.shape == (value(name).shape[0], 1) if turned else size.size == 1 or size.shape == (1, value(name).shape[1]))
        if turned:
            nodes.append(node("Transpose", [name], [f"{k}_w"], perm=[1, 0]))
            name = f"{k}_w"
        scales.append(numpy_helper.from_array(size.reshape(-1).astype("float32"), f"{k}_s"))
        nodes += [
            node("DynamicQuantizeLinear", [n.input[0]], [f"{k}_x", f"{k}_xs", f"{k}_xz"]),
            node("MatMulInteger", [f"{k}_x", name, f"{k}_xz"], [f"{k}_i"]),
            node("Cast", [f"{k}_i"], [f"{k}_f"], to=TensorProto.FLOAT),
            node("Mul", [f"{k}_xs", f"{k}_s"], [f"{k}_m"]),
            node("Mul", [f"{k}_f", f"{k}_m"], [n.output[0]]),
        ]
    while True:  # 아무도 쓰지 않게 된 셈을 뺀다
        used = {x for n in nodes for x in n.input} | {o.name for o in graph.output}
        keep = [n for n in nodes if any(o in used for o in n.output)]
        if len(keep) == len(nodes):
            break
        nodes = keep
    kept = [i for i in [*graph.initializer, *scales] if i.name in used]
    for i in kept:
        if i.HasField("raw_data") and len(i.raw_data) > 4096:
            at = raw.find(i.raw_data)
            assert at >= 0 and raw.find(i.raw_data, at + 1) < 0  # 한 곳에만 있어야 한다
            place = {"location": source.name, "offset": str(at), "length": str(len(i.raw_data))}
            i.ClearField("raw_data")
            i.data_location = TensorProto.EXTERNAL
            for key, text in place.items():
                row = i.external_data.add()
                row.key, row.value = key, text
    del graph.node[:]
    graph.node.extend(nodes)
    del graph.initializer[:]
    graph.initializer.extend(kept)
    model.producer_name = "audivia"
    out.write_bytes(model.SerializeToString())
    print(f"바꾼 곱셈 {count}곳, {out.stat().st_size // 1000}KB")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]))
