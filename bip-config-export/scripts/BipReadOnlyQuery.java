import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.sql.*;
import java.util.*;
import java.util.regex.Pattern;

/**
 * Read-only DM query runner for bip-config-export.
 * usage: BipReadOnlyQuery <env-file> <sql-file> <out.csv> [name=value ...]
 * SQL may use :name placeholders; every value is bound as a string parameter.
 */
public class BipReadOnlyQuery {
    static final Pattern SELECT_ONLY = Pattern.compile("^\\s*(select|with)\\b", Pattern.CASE_INSENSITIVE);
    static final Pattern FORBIDDEN = Pattern.compile("\\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|commit|rollback|execute|call|lock)\\b", Pattern.CASE_INSENSITIVE);

    static String csv(String value) {
        if (value == null) return "";
        if (value.contains(",") || value.contains("\"") || value.contains("\n") || value.contains("\r")) {
            return "\"" + value.replace("\"", "\"\"") + "\"";
        }
        return value;
    }

    static String stripComments(String sql) {
        StringBuilder out = new StringBuilder();
        boolean inString = false;
        for (int i = 0; i < sql.length(); i++) {
            char ch = sql.charAt(i);
            if (!inString && ch == '-' && i + 1 < sql.length() && sql.charAt(i + 1) == '-') {
                while (i < sql.length() && sql.charAt(i) != '\n') i++;
                out.append('\n');
                continue;
            }
            if (ch == '\'') inString = !inString;
            out.append(ch);
        }
        return out.toString();
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 3) {
            System.err.println("usage: BipReadOnlyQuery <env-file> <sql-file> <out.csv> [name=value ...]");
            System.exit(2);
        }
        Map<String, String> params = new HashMap<>();
        for (int i = 3; i < args.length; i++) {
            int eq = args[i].indexOf('=');
            if (eq <= 0) throw new IllegalArgumentException("bad param: " + args[i]);
            params.put(args[i].substring(0, eq).toLowerCase(Locale.ROOT), args[i].substring(eq + 1));
        }
        String sql = stripComments(new String(Files.readAllBytes(Paths.get(args[1])), StandardCharsets.UTF_8)).trim();
        while (sql.endsWith(";")) sql = sql.substring(0, sql.length() - 1).trim();
        if (!SELECT_ONLY.matcher(sql).find() || FORBIDDEN.matcher(sql).find() || sql.contains(";")) {
            System.err.println("REJECTED: only a single SELECT/WITH statement is allowed");
            System.exit(3);
        }

        List<String> order = new ArrayList<>();
        StringBuilder bound = new StringBuilder();
        boolean inString = false;
        for (int i = 0; i < sql.length(); i++) {
            char ch = sql.charAt(i);
            if (ch == '\'') inString = !inString;
            if (!inString && ch == ':' && i + 1 < sql.length() && Character.isLetter(sql.charAt(i + 1))) {
                int j = i + 1;
                while (j < sql.length() && (Character.isLetterOrDigit(sql.charAt(j)) || sql.charAt(j) == '_')) j++;
                String name = sql.substring(i + 1, j).toLowerCase(Locale.ROOT);
                if (!params.containsKey(name)) throw new IllegalArgumentException("missing param: " + name);
                order.add(name);
                bound.append('?');
                i = j - 1;
                continue;
            }
            bound.append(ch);
        }

        Properties env = new Properties();
        try (InputStream in = new FileInputStream(args[0])) {
            env.load(in);
        }
        String url = "jdbc:dm://" + env.getProperty("DB_HOST") + ":" + env.getProperty("DB_PORT");
        Class.forName("dm.jdbc.driver.DmDriver");
        long start = System.currentTimeMillis();
        int rows = 0;
        try (Connection conn = DriverManager.getConnection(url, env.getProperty("DB_USER"), env.getProperty("DB_PASS"))) {
            conn.setReadOnly(true);
            conn.setAutoCommit(false);
            try (PreparedStatement st = conn.prepareStatement(bound.toString())) {
                st.setQueryTimeout(180);
                for (int i = 0; i < order.size(); i++) st.setString(i + 1, params.get(order.get(i)));
                st.setFetchSize(2000);
                try (ResultSet rs = st.executeQuery();
                     Writer out = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(args[2]), StandardCharsets.UTF_8))) {
                    ResultSetMetaData meta = rs.getMetaData();
                    int cols = meta.getColumnCount();
                    for (int i = 1; i <= cols; i++) out.write((i > 1 ? "," : "") + csv(meta.getColumnLabel(i).toUpperCase(Locale.ROOT)));
                    out.write("\n");
                    while (rs.next()) {
                        for (int i = 1; i <= cols; i++) out.write((i > 1 ? "," : "") + csv(rs.getString(i)));
                        out.write("\n");
                        rows++;
                    }
                }
            } finally {
                try {
                    if (!conn.isClosed()) conn.rollback();
                } catch (SQLException ignored) {}
            }
        }
        System.out.println("rows=" + rows + " ms=" + (System.currentTimeMillis() - start));
    }
}
