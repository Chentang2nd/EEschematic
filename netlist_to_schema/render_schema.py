"""
render_schema.py - 使用 Schemdraw 将 EEschematic JSON 渲染为标准电路原理图

用法:
    python render_schema.py --input schema.json --output schematic.png [--scale 0.15] [--netlist netlist.cir]

依赖:
    pip install schemdraw

说明:
    - 读取 EEschematic 生成的 JSON 格式原理图数据
    - 使用 Schemdraw 库绘制标准的 IEEE 电子元器件符号
    - 支持的元器件: NMOS, PMOS, 电阻, 电容, 直流电压源, VDD, GND 等
    - 自动从 JSON 中读取连线信息并绘制导线
"""

import argparse
import json
import os
import sys
from collections import defaultdict

import schemdraw
import schemdraw.elements as elm


# ============================================================
# 坐标缩放: EEschematic 的坐标范围是 [-60, 60]，
# Schemdraw 中元器件尺寸约为 1~2 单位，需要缩放
# ============================================================
DEFAULT_SCALE = 0.15


# ============================================================
# 元器件类型映射: EEschematic typeName -> Schemdraw 元素类
# ============================================================
COMPONENT_MAP = {
    'nFET': elm.NMos,
    'pFET': elm.PMos,
    'resistor': elm.Resistor,
    'capacitor': elm.Capacitor,
    'vdc': elm.SourceV,
    'idc': elm.SourceI,
    'VDD': elm.Vdd,
    'Vdd': elm.Vdd,
    'GND': elm.Ground,
    'gnd': elm.Ground,
}


def scale_coord(x, y, scale=DEFAULT_SCALE):
    """将 EEschematic 坐标系转换为 Schemdraw 坐标系"""
    return (x * scale, y * scale)


def get_element(typename, comp_data):
    """
    根据 typeName 创建对应的 Schemdraw 元素实例。
    返回 (element_class, kwargs) 元组。
    """
    cls = COMPONENT_MAP.get(typename)
    if cls is None:
        print(f"  [警告] 不支持的元器件类型: '{typename}'，将使用通用矩形代替")
        return None, {}

    value = comp_data.get('value', '')
    name = comp_data.get('name', '')

    kwargs = {}
    if typename in ('nFET', 'pFET') and value:
        # MOSFET 参数作为标签
        kwargs['label'] = f'{name}\n{value}' if name else value
    elif typename == 'resistor' and value:
        kwargs['label'] = f'{name}\n{value}' if name else value
    elif typename == 'vdc' and value:
        kwargs['label'] = f'{name}\n{value}' if name else value
    elif name:
        kwargs['label'] = name

    return cls, kwargs


def apply_transform(element, rotation_str, flip_str):
    """
    根据旋转和翻转参数对元素应用变换。
    Schemdraw 支持的旋转方向: .up(), .down(), .left(), .right()
    翻转: .flip()
    """
    rot = int(rotation_str) if rotation_str else 0
    flip = flip_str.lower() if flip_str else 'none'

    # 应用旋转 (Schemdraw 默认朝右)
    # EEschematic: 0=默认(通常朝上), 90, 180, 270
    # Schemdraw: 默认 right, 可用 up/down/left/right
    # NMos/PMos 在 schemdraw 中默认 drain在上 source在下 (竖直)
    if isinstance(rot, int):
        if rot == 0 or rot == 360:
            pass  # 保持默认方向
        elif rot == 90:
            element = element.right()
        elif rot == 180:
            element = element.down()
        elif rot == 270 or rot == -90:
            element = element.left()

    # 应用翻转
    if flip == 'horizontal':
        element = element.flip()
    elif flip == 'vertical':
        element = element.reverse()

    return element


def place_components(d, components, scale=DEFAULT_SCALE):
    """
    将所有元器件放置到画布上。
    返回一个字典: {component_name: placed_element} 用于后续连线。
    """
    placed = {}  # name -> schemdraw element

    for comp in components:
        typename = comp['typeName']
        name = comp['name']
        origin = comp['origin']
        x, y = origin['x'], origin['y']
        rotation = comp.get('rotation', '0')
        flip = comp.get('flip', 'none')

        sx, sy = scale_coord(x, y, scale)

        cls, kwargs = get_element(typename, comp)
        if cls is None:
            continue

        try:
            elem = cls(**kwargs)
            elem = apply_transform(elem, rotation, flip)
            placed_elem = d.add(elem.at((sx, sy)))
            placed[name] = placed_elem
            print(f"  放置 {typename} '{name}' @ ({sx:.1f}, {sy:.1f})")
        except Exception as e:
            print(f"  [错误] 放置 {typename} '{name}' 失败: {e}")

    return placed


def get_terminal_anchor(element, terminal_name, comp_type_name):
    """
    根据终端名称获取对应 Schemdraw anchor 点。

    对于 MOSFET: D->drain, G->gate, S->source, B->bulk(用source附近)
    对于电压源: pos->start, neg->end (或 iend)
    对于 VDD/GND: VDD/GND -> start/end
    """
    if element is None:
        return None

    term_lower = terminal_name.lower() if terminal_name else ''

    # MOSFET 终端映射
    mos_term_map = {
        'd': 'drain',
        'g': 'gate',
        's': 'source',
        'b': 'source',  # bulk 通常与 source 相连或靠近 source
    }

    if term_lower in mos_term_map:
        anchor_name = mos_term_map[term_lower]
        if hasattr(element, anchor_name):
            return getattr(element, anchor_name)

    # 电压源终端映射
    if term_lower in ('pos', 'p', '+'):
        if hasattr(element, 'istart'):
            return element.istart
        if hasattr(element, 'start'):
            return element.start
    if term_lower in ('neg', 'n', '-'):
        if hasattr(element, 'iend'):
            return element.iend
        if hasattr(element, 'end'):
            return element.end

    # VDD / GND
    if term_lower in ('vdd', 'gnd'):
        if hasattr(element, 'start'):
            return element.start
        if hasattr(element, 'end'):
            return element.end

    # 兜底：返回 center 或 start
    for attr_name in ('center', 'start', 'end'):
        if hasattr(element, attr_name):
            return getattr(element, attr_name)

    return None


def draw_wires(d, wires, placed_components, scale=DEFAULT_SCALE):
    """
    根据 JSON 中的 wires 数组绘制连线。
    每条 wire 包含 startLocation、relativePaths、endLocation。
    """
    if not wires:
        print("  [提示] 无连线数据")
        return

    drawn_count = 0
    skipped_count = 0

    for wire in wires:
        start_loc = wire.get('startLocation', {})
        end_loc = wire.get('endLocation', {})
        paths = wire.get('relativePaths', [])

        start_prop = start_loc.get('prop', {})
        end_prop = end_loc.get('prop', {})

        start_inst = start_prop.get('instanceName', '')
        start_term = start_prop.get('terminalName', '')
        end_inst = end_prop.get('instanceName', '')
        end_term = end_prop.get('terminalName', '')

        # 查找已放置的元件
        start_elem = placed_components.get(start_inst)
        end_elem = placed_components.get(end_inst)

        if start_elem is None or end_elem is None:
            missing = []
            if start_elem is None:
                missing.append(f"起始器件 '{start_inst}'")
            if end_elem is None:
                missing.append(f"终止器件 '{end_inst}'")
            print(f"  [警告] 跳过连线: 找不到 {', '.join(missing)}")
            skipped_count += 1
            continue

        # 获取锚点位置
        start_anchor = get_terminal_anchor(start_elem, start_term, start_loc.get('type', ''))
        end_anchor = get_terminal_anchor(end_elem, end_term, end_loc.get('type', ''))

        if start_anchor is None or end_anchor is None:
            print(f"  [警告] 跳过连线 {start_inst}.{start_term} -> {end_inst}.{end_term}: 无法获取锚点")
            skipped_count += 1
            continue

        # 绘制连线
        try:
            d.add(elm.Line().at(start_anchor).to(end_anchor))
            drawn_count += 1
        except Exception as e:
            print(f"  [警告] 连线失败 {start_inst}.{start_term} -> {end_inst}.{end_term}: {e}")
            skipped_count += 1

    print(f"  连线完成: 绘制 {drawn_count} 条, 跳过 {skipped_count} 条")


def extract_connections_from_netlist(netlist_text, node_positions_csv=None):
    """
    从 SPICE 网表和节点位置 CSV 提取连线信息（备用方案）。
    当 JSON 中没有 wires 字段时使用此方法。
    """
    from collections import defaultdict as dd
    import csv

    # 解析网表
    components = []
    for line in netlist_text.strip().split('\n'):
        line = line.strip()
        if not line or line.startswith('*') or line.startswith('.'):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        if parts[0].startswith(('M', 'm')):
            components.append(('mos', parts[0], parts[1:5]))
        elif parts[0].startswith(('R', 'r')):
            components.append(('resistor', parts[0], parts[1:3]))
        elif parts[0].startswith(('C', 'c')):
            components.append(('capacitor', parts[0], parts[1:3]))
        elif parts[0].startswith(('V', 'v')):
            components.append(('source', parts[0], parts[1:3]))

    # 如果有 CSV，读取节点坐标
    node_coords = {}
    if node_positions_csv and os.path.exists(node_positions_csv):
        with open(node_positions_csv, 'r') as f:
            reader = csv.reader(f)
            next(reader, None)  # skip header
            for row in reader:
                if len(row) >= 3:
                    node_coords[row[0]] = (float(row[1]), float(row[2]))

    return components, node_coords


def render_schema(json_path, output_path, scale=DEFAULT_SCALE, netlist_path=None):
    """
    主渲染函数: 读取 JSON 并渲染为电路图。

    Args:
        json_path: EEschematic 输出的 JSON 文件路径
        output_path: 输出图片路径 (.png/.svg/.pdf)
        scale: 坐标缩放因子
        netlist_path: 可选的 SPICE 网表文件（用于补充连线信息）
    """
    print(f"读取 JSON: {json_path}")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    components = data.get('componentInstances', [])
    wires = data.get('wires', [])

    if not components:
        print("[错误] JSON 中未找到 componentInstances 数据")
        return False

    print(f"找到 {len(components)} 个元器件, {len(wires)} 条连线")

    # 创建画布
    d = schemdraw.Drawing()

    # 放置元器件
    print("\n--- 放置元器件 ---")
    placed = place_components(d, components, scale)

    # 绘制连线
    print("\n--- 绘制连线 ---")
    if wires:
        draw_wires(d, wires, placed, scale)
    else:
        print("  [提示] JSON 中无 wires 数据，尝试从网表提取...")
        if netlist_path and os.path.exists(netlist_path):
            with open(netlist_path, 'r') as f:
                netlist_text = f.read()
            comps, coords = extract_connections_from_netlist(netlist_text)
            print(f"  从网表解析到 {len(comps)} 个组件")

    # 保存输出
    print(f"\n保存图片到: {output_path}")
    ext = os.path.splitext(output_path)[1].lower()

    try:
        if ext == '.svg':
            d.save(output_path)
        elif ext == '.pdf':
            d.save(output_path)
        else:
            # 默认 PNG
            d.save(output_path)
        print("渲染完成!")
        return True
    except Exception as e:
        print(f"[错误] 保存失败: {e}")
        # 尝试其他格式
        for alt_ext in ['.png', '.svg', '.pdf']:
            alt_path = os.path.splitext(output_path)[0] + alt_ext
            try:
                d.save(alt_path)
                print(f"已保存为备选格式: {alt_path}")
                return True
            except Exception:
                continue
        return False


def demo():
    """
    演示模式: 用内置示例数据生成电路图，验证渲染效果。
    演示一个简单的 CMOS 反相器电路。
    """
    demo_json = {
        "componentInstances": [
            {
                "typeName": "pFET",
                "name": "M1",
                "value": "pmos W=1u L=0.18u",
                "origin": {"x": 0, "y": 20},
                "rotation": "0",
                "flip": "none"
            },
            {
                "typeName": "nFET",
                "name": "M2",
                "value": "nmos W=2u L=0.18u",
                "origin": {"x": 0, "y": 5},
                "rotation": "0",
                "flip": "none"
            },
            {
                "typeName": "VDD",
                "name": "VDD",
                "value": "",
                "origin": {"x": 0, "y": 35},
                "rotation": "0",
                "flip": "none"
            },
            {
                "typeName": "GND",
                "name": "GND",
                "value": "",
                "origin": {"x": 0, "y": -10},
                "rotation": "0",
                "flip": "none"
            },
            {
                "typeName": "vdc",
                "name": "Vin",
                "value": "DC 0.9",
                "origin": {"x": -25, "y": 8},
                "rotation": "0",
                "flip": "none"
            },
            {
                "typeName": "resistor",
                "name": "RL",
                "value": "10k",
                "origin": {"x": 18, "y": 12},
                "rotation": "90",
                "flip": "none"
            }
        ]
    }

    output = os.path.join(os.path.dirname(__file__), 'demo_schematic.png')
    print("=" * 50)
    print("EEschematic 渲染演示 - CMOS 反相器")
    print("=" * 50)
    render_schema_from_dict(demo_json, output)


def render_schema_from_dict(data, output_path, scale=DEFAULT_SCALE):
    """
    从字典数据直接渲染（供 demo 使用）。
    """
    components = data.get('componentInstances', [])
    wires = data.get('wires', [])

    if not components:
        print("[错误] 无元器件数据")
        return False

    print(f"找到 {len(components)} 个元器件, {len(wires)} 条连线")

    d = schemdraw.Drawing()

    # 放置元器件
    print("\n--- 放置元器件 ---")
    placed = place_components(d, components, scale)

    # 绘制连线
    print("\n--- 绘制连线 ---")
    if wires:
        draw_wires(d, wires, placed, scale)

    # 对 demo 场景自动添加一些基本连线
    if not wires and len(placed) >= 4:
        print("  [Demo] 自动添加基本连线...")
        auto_connect_demo(d, placed)

    print(f"\n保存图片到: {output_path}")
    try:
        d.save(output_path)
        print("渲染完成!")
        return True
    except Exception as e:
        print(f"[错误] 保存失败: {e}")
        return False


def auto_connect_demo(d, placed):
    """
    为演示模式自动添加一些合理的连线。
    """
    m1 = placed.get('M1')
    m2 = placed.get('M2')
    vdd = placed.get('VDD')
    gnd = placed.get('GND')
    vin = placed.get('Vin')
    rl = placed.get('RL')

    if vdd and m1:
        try:
            d.add(elm.Line().at(vdd.end).to(m1.drain))
            print("    VDD -> M1.drain")
        except Exception:
            pass

    if m1 and m2:
        try:
            d.add(elm.Line().at(m1.source).to(m2.drain))
            print("    M1.source -> M2.drain")
        except Exception:
            pass

    if m2 and gnd:
        try:
            d.add(elm.Line().at(m2.source).to(gnd.start))
            print("    M2.source -> GND")
        except Exception:
            pass

    if vin and m2:
        try:
            d.add(elm.Line().at(vin.iend if hasattr(vin, 'iend') else vin.end).to(m2.gate))
            print("    Vin -> M2.gate")
        except Exception:
            pass

    if vin and m1:
        try:
            d.add(elm.Line().at(vin.iend if hasattr(vin, 'iend') else vin.end).to(m1.gate))
            print("    Vin -> M1.gate")
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(
        description='使用 Schemdraw 将 EEschematic JSON 渲染为标准电路原理图',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 渲染 JSON 文件
  python render_schema.py --input output/schema.json --output schematic.png

  # 调整缩放比例
  python render_schema.py --input schema.json --output schematic.svg --scale 0.1

  # 运行演示
  python render_schema.py --demo

支持的元器件类型:
  nFET   -> NMOS (N型MOS场效应管)
  pFET   -> PMOS (P型MOS场效应管)
  resistor -> 电阻 (IEEE 锯齿形符号)
  capacitor -> 电容 (平板符号)
  vdc    -> 直流电压源
  idc    -> 直流电流源
  VDD    -> 电源正极
  GND    -> 接地
        """
    )
    parser.add_argument('--input', '-i', type=str,
                        help='输入的 EEschematic JSON 文件路径')
    parser.add_argument('--output', '-o', type=str,
                        help='输出图片路径 (支持 .png / .svg / .pdf)')
    parser.add_argument('--scale', '-s', type=float, default=DEFAULT_SCALE,
                        help=f'坐标缩放因子 (默认: {DEFAULT_SCALE})')
    parser.add_argument('--netlist', type=str, default=None,
                        help='可选: SPICE 网表文件，用于补充连线信息')
    parser.add_argument('--demo', action='store_true',
                        help='运行演示模式，生成示例电路图')

    args = parser.parse_args()

    if args.demo:
        demo()
        return

    if not args.input:
        parser.error("需要指定输入文件 (--input) 或使用 --demo 模式")

    if not args.output:
        base = os.path.splitext(args.input)[0]
        args.output = base + '_schematic.png'

    success = render_schema(
        json_path=args.input,
        output_path=args.output,
        scale=args.scale,
        netlist_path=args.netlist
    )

    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
