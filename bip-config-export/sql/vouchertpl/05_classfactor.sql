select cf.*, f1.displayname factor1_name,f2.displayname factor2_name,f3.displayname factor3_name,
 f4.displayname factor4_name,f5.displayname factor5_name,f6.displayname factor6_name,
 f7.displayname factor7_name,f8.displayname factor8_name,f9.displayname factor9_name
from fip_classfactor cf
left join fip_factor f1 on f1.pk_factor=cf.pk_factor1
left join fip_factor f2 on f2.pk_factor=cf.pk_factor2
left join fip_factor f3 on f3.pk_factor=cf.pk_factor3
left join fip_factor f4 on f4.pk_factor=cf.pk_factor4
left join fip_factor f5 on f5.pk_factor=cf.pk_factor5
left join fip_factor f6 on f6.pk_factor=cf.pk_factor6
left join fip_factor f7 on f7.pk_factor=cf.pk_factor7
left join fip_factor f8 on f8.pk_factor=cf.pk_factor8
left join fip_factor f9 on f9.pk_factor=cf.pk_factor9
where nvl(cf.dr,0)=0
and (:grp='*' or cf.pk_group=:grp or cf.pk_group in (select pk_org from org_orgs where code=:grp))
order by cf.pk_classfactor
