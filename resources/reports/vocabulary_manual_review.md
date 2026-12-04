# 默认词库质量复核记录

复核对象：`vocabulary_near_duplicates.json` 中自动规则命中的 2 对词条。自动规则只报告，不删除用户或内置数据。

1. `dress shirt` 与 `shirt dress`：前者是正装衬衫，后者是衬衫式连衣裙；词元相同但语义、服装类别和搭配方式不同，均保留。
2. `symmetrical composition` 与 `asymmetrical composition`：前者为对称构图，后者为非对称构图；文本编辑距离很近但含义相反，均保留，并应在规则层避免同时选择。

抽样复核：

- 人物外观：发型长度、发型结构、发色、眼睛形状与表情分别位于不同子类；`short stature` 与 `petite build` 分别描述身高和整体体型，不合并。
- 服装：`cheongsam` 与 `qipao with high collar` 是通用旗袍与具体领型约束，属于上下位词而非重复；`mini skirt` 与 `short skirt` 分别强调极短裙摆和一般短裙，内容等级均明确。
- 负面：`blurry` 与 `out of focus` 分别是结果模糊和失焦原因；`extra arms` 与 `extra limbs` 是具体部位和上位置错约束，保留有助于不同失败模式排查。
- 内容安全词只用于排除、拦截和审计，不参与普通正面随机生成。

结论：916 条有效词条通过 Schema、精确去重、分类下限和近似对复核；没有为凑数添加机械变体，也没有将近似对自动静默删除。
