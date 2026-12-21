-- 只读数据字典查询（达梦/Oracle），仅 SELECT。若当前用户看不到表，把 user_tab_columns 换成 all_tab_columns 并加 owner 条件。
-- 每次只复制下面的一条 SELECT 到独立 SQL 文件；执行器拒绝多条语句，不要直接执行整个文件。

-- 1. 分类定义相关表完整列
SELECT table_name, column_id, column_name, data_type, data_length
  FROM user_tab_columns
 WHERE table_name IN ('FIP_DOCVIEW','FIP_DOCVIEW_B','FIP_FACTOR','FIP_BILLFACTOR')
 ORDER BY table_name, column_id;

-- 2. 会计平台配置表清单（找凭证模板/分录规则表）
SELECT name, displayname, defaulttablename
  FROM md_class
 WHERE LOWER(defaulttablename) LIKE 'fip%'
 ORDER BY defaulttablename;

-- 3. 费用申请控制规则相关表及列
SELECT table_name, column_id, column_name, data_type, data_length
  FROM user_tab_columns
 WHERE table_name LIKE 'ER_MTAPP_C%'
 ORDER BY table_name, column_id;

-- 4. 参数表列名
SELECT column_id, column_name, data_type
  FROM user_tab_columns
 WHERE table_name = 'PUB_SYSINIT'
 ORDER BY column_id;

-- 5. 转换模板 ruletype 取值抽样
SELECT ruletype, COUNT(*) cnt, MIN(ruledata) sample_min, MAX(ruledata) sample_max
  FROM pub_vochange_b
 WHERE NVL(dr,0)=0
 GROUP BY ruletype;
