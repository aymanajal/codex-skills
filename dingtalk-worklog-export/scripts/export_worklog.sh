#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 --user-id <id> --name <name> --start <RFC3339> --end <RFC3339> --output-dir <relative-or-absolute-dir>" >&2
  exit 2
}

user_id=""
person_name=""
start_time=""
end_time=""
output_dir=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --user-id) user_id="$2"; shift 2 ;;
    --name) person_name="$2"; shift 2 ;;
    --start) start_time="$2"; shift 2 ;;
    --end) end_time="$2"; shift 2 ;;
    --output-dir) output_dir="$2"; shift 2 ;;
    *) usage ;;
  esac
done

[[ -n "$user_id" && -n "$person_name" && -n "$start_time" && -n "$end_time" && -n "$output_dir" ]] || usage
command -v dws >/dev/null
command -v jq >/dev/null

mkdir -p "$output_dir"
date_label="${start_time:0:10}"
base="$output_dir/${person_name}-${date_label}-钉钉回复记录"
messages_partial="$base.json.partial"
conversations_partial="$output_dir/钉钉会话列表.json.partial"

cleanup() {
  rm -f "$messages_partial" "$conversations_partial"
}
trap cleanup EXIT

dws chat +search-msg \
  --senders "$user_id" \
  --start "$start_time" \
  --end "$end_time" \
  --order asc \
  --page-all \
  --no-enrich \
  --format json > "$messages_partial"

jq empty "$messages_partial"
jq -e '.complete == true and .hasMore == false and (.failedCount // 0) == 0 and ((.failures // []) | length == 0)' "$messages_partial" >/dev/null
mv "$messages_partial" "$base.json"

dws chat +conversation-list --page-all --format json > "$conversations_partial"
jq empty "$conversations_partial"
mv "$conversations_partial" "$output_dir/钉钉会话列表.json"

jq -r --slurpfile conv "$output_dir/钉钉会话列表.json" '
  def cname($cid):
    (($conv[0].conversations // [])
      | map(select(.openConversationId == $cid))
      | .[0].conversationName) // $cid;
  (["时间","会话","消息内容","引用发送人","引用内容"] | @csv),
  (.messages[] |
    [.time, cname(.conversationId), .text,
     (.quotedMessage.sender // ""), (.quotedMessage.text // "")] | @csv)
' "$base.json" > "$base.csv"

jq -r --slurpfile conv "$output_dir/钉钉会话列表.json" '
  def cname($cid):
    (($conv[0].conversations // [])
      | map(select(.openConversationId == $cid))
      | .[0].conversationName) // $cid;
  "# \(.resolvedFilters.senders[0].selected.name // "钉钉用户") \(.queryRange.startTime[0:10]) 钉钉回复记录\n\n" +
  "导出范围：\(.queryRange.startTime) 至 \(.queryRange.endTime)\n\n" +
  "消息总数：\(.count) 条\n",
  (.messages | group_by(.conversationId)[] | . as $items |
    "\n## \(cname($items[0].conversationId))（\($items|length) 条）\n",
    ($items[] |
      "- \(.time)｜\(.text | gsub("\n"; " "))" +
      (if .quotedMessage then
        "\n  - 引用 \(.quotedMessage.sender // "未知")：\((.quotedMessage.text // "") | gsub("\n"; " "))"
       else "" end)))
' "$base.json" > "$base.md"

jq '{complete,count,failedCount,hasMore,pagesFetched,queryRange,failures}' "$base.json"
echo "$base"
