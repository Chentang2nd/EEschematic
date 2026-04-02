# EEschematic: Multimodal-LLM Based AI Agent for Schematic Generation of Analog Circuit
![Example process for schematic generation](/Fig/animation1.gif)

## Introduction

EEschematic is an AI agent designed for automatic schematic generation in analog integrated circuit design. Built upon a Multimodal Large Language Model (MLLM), EEschematic bridges the gap between SPICE-based textual netlists and human-readable circuit schematics, providing circuit designers with visual and interpretable results, integrating textual, visual, and symbolic modalities to generate schematic diagrams that preserve both functionality and readability. The agent translates SPICE netlists into editable schematic files and employs a Visual Chain-of-Thought (VCoT) strategy to iteratively refine symbol placement and wiring, enhancing circuit symmetry and clarity.

## Key Features

- **Multimodal Schematic Generation**  
  Translates SPICE netlists into schematic diagrams by integrating textual, visual, and symbolic reasoning through a multimodal LLM.

- **Visual Chain-of-Thought (VCoT)**  
  Employs iterative visual reasoning to refine component placement and wiring, ensuring schematic symmetry and visual clarity.

- **Few-Shot Substructure Learning**  
  Utilizes six analog subcircuit examples as few-shot references, enabling generalization to diverse analog topologies.

- **Editable Schematic Output**  
  Produces schematic diagrams in a **human-editable JSON-like format**, allowing manual refinement or further automated editing.

- **Bridging Text and Visual Understanding**  
  Provides circuit designers with an interpretable bridge between symbolic SPICE descriptions and schematic-level visualization.

## Acknowledgment

Chang Liu is by Peter Denyer's PhD Scholarship at The University of Edinburgh.

---

## 使用方法

### 环境要求

- Python 3.10+
- 支持多模态的大语言模型 API（如 DeepSeek GPT-4V 或 OpenAI GPT-4V）

### 安装步骤

#### 1. 克隆仓库

```bash
git clone https://github.com/eelab-dev/EEschematic.git
cd EEschematic
```

#### 2. 创建虚拟环境（使用 uv）

```bash
uv venv .venv
```

#### 3. 激活虚拟环境

```bash
# Windows
.venv\Scripts\activate

# Linux/Mac
source .venv/bin/activate
```

#### 4. 安装依赖

```bash
uv pip install numpy matplotlib pandas scipy openai boto3 python-dotenv notebook schemdraw
```

> `schemdraw` 用于将生成的 JSON 渲染为标准电路原理图（见下方"渲染原理图"章节）

#### 5. 配置 API 密钥

在项目根目录创建 `.env` 文件：

```env
OPENAI_API_BASE=https://api.deepseek.com/v1
DEEPSEEK_API_KEY=你的API密钥
```

### 使用方式

#### 使用 Jupyter Notebook（推荐）

1. 激活虚拟环境后，启动 Jupyter：

```bash
jupyter notebook
```

2. 打开测试笔记本进行测试：

- `netlist_to_schema/test.ipynb` - 主测试文件
- `netlist_to_schema/test_action_test_inv.ipynb` - 反相器测试
- `netlist_to_schema/test_action_test_ota1.ipynb` - OTA 测试
- `netlist_to_schema/test_action_test_tel1.ipynb` - TEL 测试

#### 基本工作流程

1. **准备 SPICE 网表** - 将电路网表放入 `netlist_to_schema/netlist/` 目录
2. **加载提示模板** - 项目提供多个提示文件，告诉 AI 如何处理网表
   - `place_prompt.txt` - 组件放置规则
   - `connect_prompt.txt` - 布线连接规则
   - `check_prompt.txt` - 检查修正规则
3. **运行生成** - 通过 MLLM 处理网表
4. **获取输出** - 得到 JSON 格式的可编辑原理图

### 渲染原理图（JSON -> 标准电路图）

使用 [Schemdraw](https://github.com/cdelker/schemdraw) 库将生成的 JSON 渲染为标准 IEEE 电子元器件符号的电路图。

#### 安装渲染依赖

```bash
uv pip install schemdraw
```

#### 使用方法

```bash
# 基本用法：渲染 JSON 为 PNG 图片
python netlist_to_schema/render_schema.py --input schema.json --output schematic.png

# 渲染为 SVG 矢量图
python netlist_to_schema/render_schema.py --input schema.json --output schematic.svg

# 调整缩放比例（默认 0.15）
python netlist_to_schema/render_schema.py --input schema.json --output schematic.png --scale 0.1

# 运行演示模式（生成示例 CMOS 反相器）
python netlist_to_schema/render_schema.py --demo
```

#### 支持的标准元器件符号

| EEschematic JSON 类型 | Schemdraw 符号 | 说明 |
|---|---|---|
| `nFET` | NMOS | N型 MOS 场效应管（三端） |
| `pFET` | PMOS | P型 MOS 场效应管（三端） |
| `resistor` | Resistor | IEEE 锯齿形电阻符号 |
| `capacitor` | Capacitor | 平板电容符号 |
| `vdc` | SourceV | 直流电压源 |
| `idc` | SourceI | 直流电流源 |
| `VDD` | Vdd | 电源正极符号 |
| `GND` | Ground | 接地符号 |

#### 命令行参数

| 参数 | 缩写 | 说明 |
|---|---|---|
| `--input` | `-i` | 输入 JSON 文件路径 |
| `--output` | `-o` | 输出图片路径 (.png/.svg/.pdf) |
| `--scale` | `-s` | 坐标缩放因子 (默认 0.15) |
| `--netlist` | | 可选 SPICE 网表文件，补充连线信息 |
| `--demo` | | 演示模式，生成示例电路图 |

### 项目目录结构

```
EEschematic/
├── agent_test_gemini/        # Gemini 测试代码
├── Fig/                      # 示例动画和图片
├── netlist_to_schema/        # 核心转换模块
│   ├── netlist/             # 输入网表目录
│   ├── *.prompt.txt         # 各种提示模板
│   ├── *.png               # 参考图片（布局/布线示例）
│   ├── render_schema.py    # JSON 渲染为电路图脚本
│   └── test*.ipynb         # 测试笔记本
├── .env                      # API 配置文件（需手动创建）
└── .venv/                    # Python 虚拟环境
```

### 依赖列表

| 包 | 说明 |
|---|---|
| numpy | 数值计算 |
| matplotlib | 绘图 |
| pandas | 数据处理 |
| scipy | 科学计算 |
| openai | OpenAI API 调用 |
| boto3 | AWS SDK |
| python-dotenv | 环境变量管理 |
| notebook | Jupyter Notebook |
| schemdraw | 电路原理图绘制（标准 IEEE 符号） |
