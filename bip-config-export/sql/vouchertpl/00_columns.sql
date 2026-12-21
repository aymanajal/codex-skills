select table_name, column_name, data_type, column_id
from user_tab_columns
where table_name in ('FIP_TEMPLATECELL','FIP_TEMPLATEROW','FIP_TRANSTEMPLATE','FIP_TEMPLATEASSIGN','FIP_TEMPLATECONTENT')
order by table_name, column_id
