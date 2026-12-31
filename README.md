# Alibaba Product Collector

面向 GPT / Codex 协作的商品采集与阿里巴巴国际站批量上传工具。将原来保存在单台电脑上的采集规则整理成可共享、可检查的项目，支持显卡、HDD、CPU，以及 Router-Switch 的交换机、机箱和电源目录。

**其他 GPT 账户从 [GPT_START_HERE.md](GPT_START_HERE.md) 开始。** 可直接分享本仓库链接，或下载 ZIP 后上传给 GPT；Codex 可直接克隆仓库运行。项目是代码和规则库，不是已托管的在线采集服务，也不会自动安装到其他 GPT 账户。浏览器读取、代码执行、文件上传和 GitHub 写入能力由各账户自己的环境提供。

## 已包含

- 13 个可独立选择的配置：`gpu_all`、`gpu_asus`、`gpu_gigabyte`、`gpu_msi`、`hdd`、`cpu`、`juniper`、`cisco_catalyst`、`cisco_enterprise`、`cisco_nexus`、`dell`、`mellanox`、`hpe`。
- 公共页面浏览器采集器：自动翻页、保留原链接筛选参数、逐详情页图片与参数、下载检查点、主动停止及遇到限流停止。
- Decimal 定价、固定欧元兑美元 1.09、折扣和四舍五入、按折后整数价计算 MOQ。
- 90～115 字符标题检查、完整型号置前、简洁型号少于 40 字符、禁止促销词检查。
- 1254×1254 图片处理，保留完整外观后居中补白，输出文件哈希和图片来源记录。
- 对经过复核的结构化商品生成上传单元格、价格清单、待补清单和完整参数；可将字面值写入用户提供的原生 XLSX 模板，保留其他工作表、验证和保护等原生部件。
- 离线单元测试和 GitHub Actions 检查；Actions 不运行采集，也不发布商品。

历史商品价格、采集结果、客户文件、浏览器凭据和本机模板均未纳入仓库。原始规则已去除本机路径和历史运行状态，保存在 `rules_archive/`，便于 GPT 理解各批次差异；可执行配置在 `profiles/`。

## 快速运行

需要 Python 3.10+。图片处理需要 Pillow；其余核心命令仅使用 Python 标准库。Node.js 仅用于 JavaScript 语法检查。

```bash
git clone https://github.com/xum1996/alibaba-product-collector.git
cd alibaba-product-collector
python -m pip install -r requirements.txt
python -m collector profiles
python -m unittest discover -s tests -v
```

查看 HPE 定价示例，1000 美元原价得到 600 美元单价、MOQ 10：

```bash
python -m collector price --profile hpe --amount 1000 --currency USD
```

生成目录采集脚本：

```bash
python -m collector browser-script --profile hpe --output outputs/collect_hpe.js
```

在 Edge 打开配置里的目标目录，通过所在环境支持的正常浏览器工具执行生成的脚本；人工运行可使用开发者工具的 Snippets。脚本默认只采集目录，屏幕左上角提供下载 JSON 和停止按钮。它会低速读取公开页面，不修改商品网站数据；遇到 HTTP 403/429 或验证页面会停止。具体选择器随网站变化，首次运行必须抽查，不能把历史件数当作当前件数。

先检查目录清单的商品范围，再将要采集的详情 URL 写为 JSON 数组，例如 `data/selected_urls.json`，生成详情采集脚本：

```bash
python -m collector browser-script --profile hpe --include data/selected_urls.json --output outputs/collect_details.js
```

该脚本重新核对目录并采集选定详情。可用 `--target https://...` 替换本次目标，多目录时重复传入该参数。**只允许同一站点来源**；Geizhals 保留重复的 `hloc` 参数。脚本不自动判断交换机配件类别，不自动把目录缩略图当作详情第一张主图。

然后由 GPT / 操作者核对型号、商品类型、当前价格、参数和主图，按 [数据格式](docs/DATA_FORMAT.md) 整理 `data/reviewed.json`。仓库中的 `examples/reviewed.example.json` 是虚构演示数据，不能当真实商品上传。

```bash
python -m collector build --profile hpe --input data/reviewed.json --output-dir outputs/hpe
```

如已提供对应阿里巴巴原生空白类目模板：

```bash
python -m collector build --profile hpe --input data/reviewed.json --template templates/Switches.xlsx --output-dir outputs/hpe
```

模板含 `Template` 工作表，前两行为原生表头，商品从第 3 行开始。若模板指纹与保存的映射不同，先人工检查列名、必填项和隐藏验证，修订对应配置；只有确认映射仍然适用时才传入 `--allow-reviewed-template-change`。不要把已有商品的工作簿当作空白模板。导出后核对真实保存文件；平台上传前还需补商业资料和复核类目。

## 定价与范围

| 配置 | 折后乘数 | 原价门槛 | 关键范围 |
| --- | --- | --- | --- |
| GPU / HDD / CPU | 0.70 | 无额外门槛 | 以目标网址当前目录为准，币种明确后换算 |
| Juniper / Catalyst 9200、9300、1000、1200 | 0.70 | 无额外门槛 | 历史规则独立保留，按各 URL 库存筛选，缺主图/价格跳过 |
| Cisco Enterprise | 0.70 | 原始 USD ≥500 | 交换机、机箱、电源；排除独立配件 |
| Cisco Nexus / Dell / Mellanox / HPE | 0.60 | 原始 USD ≥500 | 以各配置允许类别和排除规则为准 |

金额必须来自当前明确售价，不用划线 MSRP、报价占位或空值。美元来源不重复换汇；欧元来源固定 ×1.09。取整用 ROUND_HALF_UP。不能声称这里自动验证了全网最低价或一级代理价。

| 折后整数 USD 单价 | MOQ |
| --- | --- |
| ≤50 | 100 |
| 51～100 | 50 |
| 101～1000 | 10 |
| ≥1001 | 2 |

单价与第一档阶梯价相同，MOQ 与第一档数量相同，其他阶梯留空。默认产地 China、私模 No、状态 New 是原业务约定，需与实际供货核对；已确认翻新品应按证据覆盖状态。HDD 套装按整套报价，使用 `Set/Sets`，不能擅自拆分为单盘价。

## 图片与 GitHub

CPU、HDD、交换机仅详情页正序第一张；全品牌 GPU 从第 3 张起，少于 3 张从第一张起；MSI GPU 使用历史保存的倒序规则。ASUS/GIGABYTE 和所有其他配置以各 JSON 中 `images.order` 为准，不共享一个全局图片顺序。

下载实际选定图片后，将原始图片顺序、来源地址和本地文件按 [数据格式](docs/DATA_FORMAT.md) 写入 JSON：

```bash
python -m collector images --profile hpe --input data/image_sources.json --output-dir outputs/hpe_images --prefix router-switch/hpe/MY_RUN
```

生成的 `image_manifest.local.json` 含本地路径，不应直接公开。上传 JPEG 时使用自己有权限的图片仓库和独立运行目录，公开元数据先去掉 `file` 字段。可用已授权的 GitHub 连接一次创建 blobs/tree/commit，然后在更新分支时使用 expected head 防止覆盖他人提交。逐文件核对仓库 blob SHA，并抽检 raw JPEG 下载结果；工作簿 `image_urls` 必须使用完整提交 SHA 的不可变 raw 链接。

若原图是缺图占位、Logo、包装箱或配件拼图，按配置排除或用经过视觉检查的同系列主体图替代，并记录 donor 型号、来源及外观差异。项目不会自动识别图片内容或自动证明同系列关系。

## 参数与标题

厂家型号级资料优先，销售页参数与厂家参数保留各自来源。组合接口不双计，上联和接入口分开，机箱最大容量不能当已安装配置，设备净重不能当包装毛重。每行最多 10 组自定义属性，名称≤40、值≤70 字符；其余参数随清单保留。未知参数、OS、电源/风扇装箱、实际库存、HS 编码、包装、物流和交期留空并列入待补清单。

标题结构为完整型号＋准确核心品类＋已核实关键规格＋相关应用词。长度是用户指定的 90～115 字符规则；项目不会自动编造关键词搜索量，不承诺曝光增长。可参考 [Alibaba.com 商品名称指南](https://activity.alibaba.com/ggs/product_name.html)，实际平台规则应在使用时重新核对。详细工作流见 [GPT_START_HERE.md](GPT_START_HERE.md)。

## 测试

```bash
python -m unittest discover -s tests -v
node --check browser/collect.js
```

测试覆盖 USD/EUR 定价、MOQ 边界、四舍五入、图片顺序与补白、标题/复核门槛、CSV 字面值和 XLSX 原生部件保留。测试不代表目标网站当前所有选择器和商品参数均已在线验证。输出目录默认 Git 忽略，避免误公开工作簿和采集数据。
