#!/bin/bash
# SSE Data Fetcher - 获取上海证券交易所数据并存入SQLite

DB_PATH="/root/.openclaw/workspace/sse_data.db"
LOG_PATH="/root/.openclaw/workspace/sse_fetch.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_PATH"
}

# 获取最新交易日期的数据
fetch_latest() {
    local date=$1
    
    log "Fetching data for $date..."
    
    # 获取统计数据
    stats=$(curl -s "https://query.sse.com.cn/commonQuery.do?jsonCallBack=cb&sqlId=COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L&PRODUCT_NAME=%E8%82%A1%E7%A5%A8%2C%E4%B8%BB%E6%9D%BF%2C%E7%A7%91%E5%88%9B%E6%9D%BF&type=inParams&TRADE_DATE=$date" \
        -H "Referer: https://www.sse.com.cn/" \
        -H "User-Agent: Mozilla/5.0" 2>/dev/null)
    
    # 解析统计数据
    echo "$stats" | python3 -c "
import sys, json, sqlite3

data = sys.stdin.read()
if data.startswith('cb('):
    data = data[3:-1]

try:
    j = json.loads(data)
    results = j.get('result', [])
    if not results:
        print('NO_DATA')
        sys.exit(0)
    
    conn = sqlite3.connect('$DB_PATH')
    cur = conn.cursor()
    
    for r in results:
        trade_date = r.get('TRADE_DATE', '')
        product_name = r.get('PRODUCT_NAME', '')
        product_code = {'股票': '17', '主板': '01', '科创板': '03'}.get(product_name, '')
        
        # 检查是否已存在
        cur.execute('SELECT id FROM stock_statistics WHERE trade_date=? AND product_name=?', 
                    (trade_date, product_name))
        if cur.fetchone():
            print(f'SKIP $date $product_name - already exists')
            continue
        
        cur.execute('''INSERT INTO stock_statistics 
            (trade_date, product_name, product_code, list_com_num, security_num, 
             total_issue_vol, nego_issue_vol, total_value, nego_value, avg_pe_ratio, total_trade_amt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (trade_date, product_name, product_code,
             r.get('LIST_COM_NUM'), r.get('SECURITY_NUM'),
             r.get('TOTAL_ISSUE_VOL'), r.get('NEGO_ISSUE_VOL'),
             r.get('TOTAL_VALUE'), r.get('NEGO_VALUE'),
             r.get('AVG_PE_RATIO'), r.get('TOTAL_TRADE_AMT')))
        print(f'INSERT $date $product_name OK')
    
    conn.commit()
    conn.close()
except Exception as e:
    print(f'ERROR: {e}')
" 2>&1
    
    # 获取成交概况
    trading=$(curl -s "https://query.sse.com.cn/commonQuery.do?jsonCallBack=cb&sqlId=COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C&PRODUCT_CODE=01%2C02%2C03%2C17&type=inParams&SEARCH_DATE=$date" \
        -H "Referer: https://www.sse.com.cn/" \
        -H "User-Agent: Mozilla/5.0" 2>/dev/null)
    
    echo "$trading" | python3 -c "
import sys, json, sqlite3

data = sys.stdin.read()
if data.startswith('cb('):
    data = data[3:-1]

try:
    j = json.loads(data)
    results = j.get('result', [])
    if not results:
        print('NO_TRADING_DATA')
        sys.exit(0)
    
    conn = sqlite3.connect('$DB_PATH')
    cur = conn.cursor()
    
    for r in results:
        trade_date = r.get('TRADE_DATE', '')
        product_code = r.get('PRODUCT_CODE', '')
        
        # 检查是否已存在
        cur.execute('SELECT id FROM daily_trading WHERE trade_date=? AND product_code=?', 
                    (trade_date, product_code))
        if cur.fetchone():
            print(f'SKIP trading $date $product_code - already exists')
            continue
        
        cur.execute('''INSERT INTO daily_trading 
            (trade_date, product_code, list_num, trade_vol, trade_amt, trade_num,
             total_value, nego_value, avg_pe_rate, total_to_rate, nego_to_rate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (trade_date, product_code,
             r.get('LIST_NUM'), r.get('TRADE_VOL'), r.get('TRADE_AMT'), r.get('TRADE_NUM'),
             r.get('TOTAL_VALUE'), r.get('NEGO_VALUE'),
             r.get('AVG_PE_RATE'), r.get('TOTAL_TO_RATE'), r.get('NEGO_TO_RATE')))
        print(f'INSERT trading $date $product_code OK')
    
    conn.commit()
    conn.close()
except Exception as e:
    print(f'ERROR: {e}')
" 2>&1
}

# 批量获取历史数据 (从start_date到end_date)
fetch_range() {
    local start_date=$1
    local end_date=$2
    
    log "Fetching range: $start_date to $end_date"
    
    # 遍历每日数据
    current=$(date -d "$start_date" +%Y%m%d)
    end=$(date -d "$end_date" +%Y%m%d)
    
    while [ "$current" -le "$end" ]; do
        # 格式化为 YYYY-MM-DD
        date_str=$(date -d "$current" +%Y-%m-%d 2>/dev/null || date -j -f %Y%m%d "$current" +%Y-%m-%d)
        
        # 检查是否是工作日 (周一到周五)
        day_of_week=$(date -d "$date_str" +%u 2>/dev/null || date -j -f %Y-%m-%d "$date_str" +%u)
        
        if [ "$day_of_week" -le 5 ]; then
            fetch_latest "$date_str"
        fi
        
        # 下一天
        current=$(date -d "$date_str + 1 day" +%Y%m%d 2>/dev/null || date -j -f %Y%m%d "$current" -v+1d +%Y%m%d)
    done
}

# 主逻辑
if [ "$1" == "--range" ]; then
    fetch_range "$2" "$3"
elif [ "$1" == "--latest" ]; then
    # 获取最新交易日 (通常是昨天或今天)
    latest=$(curl -s "https://query.sse.com.cn/commonQuery.do?jsonCallBack=cb&sqlId=COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L&PRODUCT_NAME=%E8%82%A1%E7%A5%A8%2C%E4%B8%BB%E6%9D%BF%2C%E7%A7%91%E5%88%9B%E6%9D%BF&type=inParams&TRADE_DATE=" \
        -H "Referer: https://www.sse.com.cn/" \
        -H "User-Agent: Mozilla/5.0" 2>/dev/null | grep -o '"TRADE_DATE":"[^"]*"' | head -1 | cut -d'"' -f4)
    
    if [ -n "$latest" ]; then
        date_formatted=$(date -d "$latest" +%Y-%m-%d 2>/dev/null || date -j -f %Y%m%d "$latest" +%Y-%m-%d)
        fetch_latest "$date_formatted"
    fi
else
    # 默认获取最新数据
    fetch_latest "$(date -d 'yesterday' +%Y-%m-%d)"
fi

log "Done. Current records:"
sqlite3 "$DB_PATH" "SELECT COUNT(*) as total FROM stock_statistics; SELECT COUNT(*) as total FROM daily_trading;" >> "$LOG_PATH"
