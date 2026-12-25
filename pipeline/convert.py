import onnx
from onnx import TensorProto, helper, numpy_helper
from onnxruntime.quantization import QuantType, quantize_dynamic
from onnxruntime.quantization.shape_inference import quant_pre_process

from scoring.features import WIDTH


def export(net, output):
    nodes, weights = [], []
    source = "features"
    for i, (matrix, bias) in enumerate(zip(net.coefs_, net.intercepts_)):
        w, b, mul, add = f"w{i}", f"b{i}", f"mul{i}", f"add{i}"
        weights.extend([numpy_helper.from_array(matrix, w), numpy_helper.from_array(bias, b)])
        nodes.append(helper.make_node("MatMul", [source, w], [mul]))
        nodes.append(helper.make_node("Add", [mul, b], [add]))
        last = i == len(net.coefs_) - 1
        source = "probability" if last else f"relu{i}"
        nodes.append(helper.make_node("Sigmoid" if last else "Relu", [add], [source]))
    graph = helper.make_graph(
        nodes,
        "credit_mlp",
        [helper.make_tensor_value_info("features", TensorProto.FLOAT, [None, WIDTH])],
        [helper.make_tensor_value_info("probability", TensorProto.FLOAT, [None, 1])],
        initializer=weights,
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    onnx.checker.check_model(model)
    onnx.save(model, output)
    quant_pre_process(output, output, skip_optimization=True, skip_symbolic_shape=True)
    optimized = output.with_suffix(".int8.onnx")
    quantize_dynamic(
        output,
        optimized,
        weight_type=QuantType.QInt8,
        per_channel=True,
        reduce_range=True,
    )
    onnx.checker.check_model(str(optimized))
    return optimized
