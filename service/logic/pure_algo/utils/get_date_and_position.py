from datetime import datetime, timezone, timedelta
from geopi import GeoPi

def get_postion_and_data(user_prompt, latitude, longitude):
    try:
        # 1. 初始化并查询位置（返回省市区及代码）
        latitude = float(latitude)
        longitude = float(longitude)
        geopi = GeoPi()
        ret = geopi.search_city(latitude, longitude)
        
        # 提取中文地名
        province = ret['province'][0] if ret['province'] else "未知"
        city = ret['city'][0] if ret['city'] else province  # 直辖市处理
        district = ret['area'][0] if ret['area'] else "未知"
        location_str = f"{province}{city}{district}"

        # 2. 获取北京时间
        beijing_tz = timezone(timedelta(hours=8))
        time_str = datetime.now(beijing_tz).strftime("%Y-%m-%d %H:%M:%S")

        return f"{user_prompt}\n\n【位置】{location_str}\n【时间】{time_str}（北京时间）"
    except:
        return user_prompt

def main():
    user_prompt = "帮我看下现在几点了，我在那里"
    latitude = 31.85809   # 注意：这里纬度在前
    longitude = 117.30947
    result = get_postion_and_data(user_prompt, latitude, longitude)
    print(result)

if __name__ == "__main__":
    main()