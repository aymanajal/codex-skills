# 环境准备（一次性）

目标：让本机能只读连上达梦 DM8 数据库并跑通 `bip_config_export.py`。共四步，约 10 分钟。

## 1. 安装 Java 和 Python

- **Python 3.9 及以上**，只用标准库，不需要 pip 安装任何包。
- **Java 11 及以上（要 JDK，不能只有 JRE）**：工具用 `java <源码文件>` 直接编译运行 `BipReadOnlyQuery.java`，需要 `jdk.compiler` 模块。
  - macOS：`brew install openjdk`，安装后 Java 在 `/opt/homebrew/opt/openjdk/bin/java`（Apple 芯片）。
  - macOS 自带的 `/usr/bin/java` 是占位程序，不能用。DBeaver 自带的 JRE 也不行，它没有 `jdk.compiler`。
  - Windows：安装 Temurin/OpenJDK 17，把 `java.exe` 路径放进环境变量 `BIP_JAVA`。
  - 验证：`java -XshowSettings:none --list-modules | grep jdk.compiler`，有输出即可。
- 工具默认找 `/opt/homebrew/opt/openjdk/bin/java`。路径不同时设置 `BIP_JAVA=<java路径>`。

## 2. 达梦 JDBC 驱动

- 驱动文件名 `DmJdbcDriver18.jar`，默认放在 `~/.config/bip/tools/lib/`；放在别处时设置 `BIP_DM_JAR=<jar路径>`。
- 来源：达梦安装目录 `drivers/jdbc/`，或 DBeaver 的驱动目录（找文件名含 `DmJdbcDriver18` 的 jar）。驱动版本应与目标达梦环境兼容，由管理员确认。
- 注意：数据库端口 1521 不代表 Oracle。这套库是达梦，用 Oracle 驱动会报连接重置。先确认数据库类型再选驱动。

## 3. 连接文件（每个环境一个）

路径和环境名对应关系：

| 命令参数 | 连接文件 |
|---|---|
| `--env test`（默认） | `~/.config/bip/db.env` |
| `--env prod` | `~/.config/bip/db.prod.env` |
| `--env <名字>` | `~/.config/bip/db.<名字>.env` |

文件内容固定四行，每行 `键=值`，没有引号和空格：

```
DB_HOST=<数据库主机>
DB_PORT=<端口>
DB_USER=<账号>
DB_PASS=<密码>
```

创建后必须收紧权限：`mkdir -p ~/.config/bip && chmod 700 ~/.config/bip && chmod 600 ~/.config/bip/db.prod.env`。

账号要求：
- **正式库一定要申请只读账号**（只授予 SELECT）。工具本身只放行 SELECT，但账号权限是第二道保险。
- 账号需要能读这些表：`pub_vochange*`、`fip_*`、`er_mtapp_c*`、`pub_sysinit`、`bd_billtype`、`bd_accasoa`、`bd_account`、`bd_defdoc`、`org_*`、`md_class`、`user_tab_columns`。
- 密码只存在这个文件里。不要写进脚本、记录、聊天、仓库或分享包。

## 4. 跑一次冒烟测试

```bash
cd <skills目录>/bip-config-export
python3 scripts/bip_config_export.py export --env test --type mtappctrl
```

约 2 秒完成，输出目录为 `<导出根目录>/test/<YYYYMMDD>/mtappctrl/`，里面有 3 个 CSV 和 `manifest.json`。成功即表示 Java、驱动、连接文件、网络都通了。

导出根目录默认为 `~/Documents/bip-export`。可用环境变量 `BIP_EXPORT_ROOT` 覆盖，
或每次加 `--out-root <目录>`；不需要修改脚本，也不应设置为公开仓库内的未忽略目录。

## 常见报错

见 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)。
