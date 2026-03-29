#!/usr/bin/env python3
"""SSE Data Fetcher - Fetches Shanghai Stock Exchange data and saves to SQLite"""

import sys
import json
import sqlite3
import subprocess
import re
import os
import urllib.parse
from datetime import datetime, timedelta

DB_PATH = "/root/.openclaw/workspace/sse_data.db"
LOG_PATH = "/root/.openclaw/workspace/sse_fetch.log"

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_PATH, "a") as f:
        f.write(f"[{ts}] {msg}\n")

def fetch_json(sql_id, params, date_field, date_val):
    """Fetch JSON from SSE API"""
    base_url = "https://query.sse.com.cn/commonQuery.do"
    # Properly URL-encode parameters
    encoded_params = urllib.parse.urlencode(params)
    url = f"{base_url}?jsonCallBack=cb&{encoded_params}"
    
    result = subprocess.run(
        ["curl", "-s", url, 
         "-H", "Referer: https://www.sse.com.cn/",
         "-H", "User-Agent: Mozilla/5.0"],
        capture_output=True, text=True
    )
    
    data = result.stdout.strip()
    
    # Parse cb(...) wrapper
    m = re.match(r'^cb\((.+)\)$', data, re.DOTALL)
    if m:
        data = m.group(1)
    
    try:
        return json.loads(data)
    except:
        return None

def save_stats(results):
    """Save stock statistics to database"""
    if not results:
        return "NO_DATA"
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    inserted = 0
    
    product_map = {'股票': '17', '主板': '01', '科创板': '03'}
    
    for r in results:
        trade_date = r.get('TRADE_DATE', '')
        product_name = r.get('PRODUCT_NAME', '')
        product_code = product_map.get(product_name, '')
        
        # Check if exists
        cur.execute('SELECT id FROM stock_statistics WHERE trade_date=? AND product_name=?',
                   (trade_date, product_name))
        if cur.fetchone():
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
        inserted += 1
    
    conn.commit()
    conn.close()
    return f"INSERT {inserted} stats rows"

def save_trading(results):
    """Save daily trading data to database"""
    if not results:
        return "NO_TRADING_DATA"
    
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    inserted = 0
    
    for r in results:
        trade_date = r.get('TRADE_DATE', '')
        product_code = r.get('PRODUCT_CODE', '')
        
        # Check if exists
        cur.execute('SELECT id FROM daily_trading WHERE trade_date=? AND product_code=?',
                   (trade_date, product_code))
        if cur.fetchone():
            continue
        
        cur.execute('''INSERT INTO daily_trading 
            (trade_date, product_code, list_num, trade_vol, trade_amt, trade_num,
             total_value, nego_value, avg_pe_rate, total_to_rate, nego_to_rate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (trade_date, product_code,
             r.get('LIST_NUM'), r.get('TRADE_VOL'), r.get('TRADE_AMT'), r.get('TRADE_NUM'),
             r.get('TOTAL_VALUE'), r.get('NEGO_VALUE'),
             r.get('AVG_PE_RATE'), r.get('TOTAL_TO_RATE'), r.get('NEGO_TO_RATE')))
        inserted += 1
    
    conn.commit()
    conn.close()
    return f"INSERT {inserted} trading rows"

def fetch_date(date_str):
    """Fetch data for a specific date"""
    log(f"Fetching {date_str}...")
    
    # Get stats
    params = {
        "sqlId": "COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L",
        "PRODUCT_NAME": "股票,主板,科创板",
        "type": "inParams",
        "TRADE_DATE": date_str
    }
    
    data = fetch_json("COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L", params, "TRADE_DATE", date_str)
    if data and data.get('result'):
        result = save_stats(data['result'])
        log(f"  Stats: {result}")
    else:
        log(f"  Stats: FAILED or no data")
    
    # Get trading overview
    params2 = {
        "sqlId": "COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C",
        "PRODUCT_CODE": "01,02,03,17",
        "type": "inParams",
        "SEARCH_DATE": date_str
    }
    
    data2 = fetch_json("COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C", params2, "SEARCH_DATE", date_str)
    if data2 and data2.get('result'):
        result2 = save_trading(data2['result'])
        log(f"  Trading: {result2}")
    else:
        log(f"  Trading: FAILED or no data")

def get_latest_trade_date():
    """Get the latest available trade date from API"""
    params = {
        "sqlId": "COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L",
        "PRODUCT_NAME": "股票,主板,科创板",
        "type": "inParams",
        "TRADE_DATE": ""
    }
    data = fetch_json("COMMON_SSE_SJ_GPSJ_GPSJZM_TJSJ_L", params, "TRADE_DATE", "")
    if data and data.get('result') and len(data['result']) > 0:
        return data['result'][0].get('TRADE_DATE', '')
    return None

def is_weekday(d):
    """Check if date is Monday-Friday (1-5)"""
    return d.weekday() < 5

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "latest"
    
    if mode == "--latest":
        # Get latest available date
        latest = get_latest_trade_date()
        if latest:
            # Convert 20260327 to 2026-03-27
            date_str = f"{latest[:4]}-{latest[4:6]}-{latest[6:8]}"
            fetch_date(date_str)
        else:
            log("Could not determine latest date")
    
    elif mode == "--range":
        start_str = sys.argv[2]
        end_str = sys.argv[3]
        
        start = datetime.strptime(start_str, "%Y-%m-%d")
        end = datetime.strptime(end_str, "%Y-%m-%d")
        
        current = start
        while current <= end:
            if is_weekday(current):
                date_str = current.strftime("%Y-%m-%d")
                fetch_date(date_str)
            current += timedelta(days=1)
    
    # Log final counts
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM stock_statistics")
    stats_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM daily_trading")
    trading_count = cur.fetchone()[0]
    conn.close()
    
    log(f"Done. Total records: {stats_count} stats, {trading_count} trading rows")

if __name__ == "__main__":
    main()
