# 复核数据约定

`build` 接收 JSON 数组，或带 `products` 数组的对象。浏览器输出是原始证据，不直接等于复核数据；需要核实后整理。`examples/reviewed.example.json` 仅演示结构。

| 字段 | 含义 |
| --- | --- |
| model | 已核实的完整连续型号；不能只从 URL 推测 |
| source_model | 复核得到的原始完整型号；必须与 model 相同 |
| short_model | 简洁型号，1～39字符，必要时与完整型号分开 |
| mpn | 可选，显卡的独立完整订购料号，写入 CJ |
| title | 完整型号＋category＋准确规格和相关词；90～115字符，含空格 |
| category | 准确英文品类，例如 Ethernet Switch、Switch Chassis、Switch Power Supply、CPU、Graphics Card、Hard Disk Drive |
| source_price | 无分隔符的十进制字符串，例如 "1000.50"；未知/报价价不填，排除商品并记录 |
| currency | USD 或 EUR，必须从页面明确确认；不能根据网址猜测 |
| source_url / captured_at | 实际销售详情链接和实际采集 ISO 时间 |
| brand / standalone_brands | 品牌属性值；以及标题型号以外需排除的独立品牌词数组 |
| unit | Piece/Pieces；HDD 套装可以是 Set/Sets，来源价格必须是整套价格 |
| image_urls | 已处理、发布并核验的图片 URL，按最终输出顺序排列；不能填本机路径或 main 分支链接 |
| attributes | 全部整理属性的对象；适合模板长度的前10项写入，其他保留为清单 |
| fields | 按已检查模板的额外参数列填写，只允许配置中的 reviewed_parameter_columns，不得覆盖价格、MOQ、图片或型号列 |
| pending | 未确认的技术/商业项目名称数组 |
| scope_reviewed | 已复核当前商品是否属于本次允许范围 |
| specifications_reviewed | 已核对参数与来源，未知及疑点另列，不能表示所有源站参数都正确 |
| gallery_order_verified | 已实际核对详情图库顺序，缺图也需确认，不可用目录缩略图代替验证 |
| price_verified | 已明确当前价格、计价单位和币种 |

所有复核开关必须为 true 才能 build。它们是检查流程记录，不是程序自动验证的真实性证明。重复完整型号会阻止导出；同型号不同包装/配置确需分行时，先确认真正完整订购型号及单独编码，不能随意追加虚构后缀。

## 额外参数列

`profiles/*.json` 中 `columns` 是价格/型号等固定字段，`reviewed_parameter_columns` 是可填写的类目技术参数列，`blank_columns` 是该工作流暂不填写的图片、阶梯和商业字段。对照实际模板表头填写：

- Switches：R 卖点、AR 通讯方式、AS 背板带宽、AT 速率、AW 功能、AX 主要接口数量等；裸机箱和电源的 AX 为空。AZ 可在有证据时填写实际状态。
- CPU：AR 基频、AS/AT 处理器品牌/系列、AU 核心类型、AX 64位支持、AY 应用、AZ 工艺、BA/BB 缓存、BE 插槽、BF 虚拟化、CC 核数、CD TDP。不能把加速频率填成基频，不能把线程数填成物理核心数。
- HDD：接口、容量、转速、缓存和尺寸等按实际模板和枚举填写。无法匹配固定选项的真实参数保留自定义属性，不能编造枚举。
- GPU：AR GPU 厂家、AT 显存类型、CG 显存容量等；不能复用 CPU/HDD 的列。

共有默认产地/状态来自用户约定，实际来源冲突时应复核覆盖；品牌本身由 `brand` 写入。缺少真实信息的 HS、包装、毛重、物流、实际库存和交期不自动填充。商业信息完整后可用原平台或明确映射后的独立流程补齐。

## 主图替换记录

有替换时增加：

```json
{
  "image_replacement": {
    "original_url": "https://source.example/placeholder.jpg",
    "donor_model": "同系列来源型号",
    "source_url": "https://source.example/donor-detail",
    "reason": "原主图为包装箱；使用同系列设备主体示意图，接口外观需核对",
    "series_match_verified": true
  }
}
```

型号外观不同的同系列示意图必须在备注中写明；不能将相近名称自动当作同系列证明。无主图且配置允许保留的商品用空 image_urls 数组，并列入缺图清单。

## 图片处理输入

```json
[
  {
    "model": "已核实完整型号",
    "source_images": [
      {"source_url": "https://source.example/original-1.jpg", "source_file": "data/images/original-1.jpg"},
      {"source_url": "https://source.example/original-2.jpg", "source_file": "data/images/original-2.jpg"}
    ]
  }
]
```

这里提供详情图库的**原始正序**，`images` 命令再应用相应配置的顺序/数量；不要提前截断到一张，也不要对已倒序图片再倒序。替换商品应提供已选定替代图和完整来源记录，不把新图伪造成原图库图片。下载步骤使用正常授权浏览器或公开资源传输工具；图片处理命令只读取本地文件，不访问网站。

生成 JPEG 后用授权 GitHub 工具发布，公开 manifest 去除 `file` 等本机字段，核对全部文件 SHA。将发布后的不可变链接按已选择顺序写入 reviewed.json 的 image_urls；`build` 不再对该最终顺序做二次反转。
