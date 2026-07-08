import os
import telebot
from telebot import types
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from datetime import datetime, timedelta
import re
from flask import Flask
from threading import Thread
from dateutil.relativedelta import relativedelta
import time 

# --- 1. MẸO GIỮ BOT LUÔN THỨC TRÊN RENDER ---
app = Flask('')

@app.route('/')
def home():
    return "Bot Johnny đang trực chiến!"

def run():
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)

# --- 2. CẤU HÌNH ---
TOKEN_TELEGRAM = '8611295413:AAFhA75QnwPR6zWvuouHDZEZKeRKkHEA_d4'
FILE_SHEET_NAME = 'Piscey_Salary_Tracker'
if os.environ.get('RENDER'):
    FILE_KEY_JSON = '/etc/secrets/google_creds.json' 
else:
    FILE_KEY_JSON = 'daidong-salary-bot-721c7a320180.json'

# --- 3. KẾT NỐI ---
scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
creds = ServiceAccountCredentials.from_json_keyfile_name(FILE_KEY_JSON, scope)
client = gspread.authorize(creds)
spreadsheet = client.open(FILE_SHEET_NAME)
sheet_data = spreadsheet.worksheet("Data")
sheet_dash = spreadsheet.worksheet("Dashboard")
sheet_hist = spreadsheet.worksheet("History")
sheet_budget = spreadsheet.worksheet("Budget") 
sheet_goals = spreadsheet.worksheet("Goals")

pending_add = {}

bot = telebot.TeleBot(TOKEN_TELEGRAM)

# --- HELPER FUNCTIONS ---
def format_vnd(amount):
    return f"{amount:,}".replace(',', '.')

def parse_money(s):
    s = s.replace(',', '.').replace(' ', '').lower()
    
    # BỘ TỪ ĐIỂN TỪ LÓNG VÀ HỆ TỶ PHÚ
    s = s.replace('tỷ', 'ty')
    s = s.replace('củ', 'tr')
    s = s.replace('lít', 'lit').replace('loét', 'lit')
    s = s.replace('rưỡi', '5').replace('ruoi', '5') # Biến chữ "rưỡi" thành số 5 ở đuôi
    
    if 'ty' in s:
        parts = s.split('ty')
        ty_val = int(re.sub(r'[^\d]', '', parts[0])) * 1000000000 if parts[0] else 0
        after_ty = re.sub(r'[^\d]', '', parts[1])
        after_val = int(after_ty.ljust(9, '0')[:9]) if after_ty else 0
        return ty_val + after_val
    elif 'tr' in s:
        parts = s.split('tr')
        tr_val = int(re.sub(r'[^\d]', '', parts[0])) * 1000000 if parts[0] else 0
        after_tr = re.sub(r'[^\d]', '', parts[1])
        after_val = int(after_tr.ljust(6, '0')[:6]) if after_tr else 0
        return tr_val + after_val
    elif 'lit' in s:
        parts = s.split('lit')
        lit_val = int(re.sub(r'[^\d]', '', parts[0])) * 100000 if parts[0] else 0
        after_lit = re.sub(r'[^\d]', '', parts[1])
        after_val = int(after_lit.ljust(5, '0')[:5]) if after_lit else 0
        return lit_val + after_val
    elif 'k' in s:
        parts = s.split('k')
        k_val = int(re.sub(r'[^\d]', '', parts[0])) * 1000 if parts[0] else 0
        after_k = re.sub(r'[^\d]', '', parts[1])
        after_val = int(after_k.ljust(3, '0')[:3]) if after_k else 0
        return k_val + after_val
    else:
        # Loại bỏ các đuôi tiền tệ hợp lệ trước khi check
        clean_s = re.sub(r'(đ|d|vnd)$', '', s)
        # Nếu vẫn còn dính chữ cái thì chắc chắn là tên khoản chi, không phải tiền
        if re.search(r'[a-z]', clean_s):
            return 0
        val = re.sub(r'[^\d]', '', clean_s)
        return int(val) if val else 0

def reindex_budget_sheet(target_ky_luong):
    all_rows = sheet_budget.get_all_values()
    if len(all_rows) <= 1: return
    
    matching_rows = []
    for idx, row in enumerate(all_rows[1:], start=2):
        if len(row) >= 2 and row[1] == target_ky_luong:
            matching_rows.append((idx, row))
            
    for stt, (original_idx, row) in enumerate(matching_rows, start=1):
            if not row[0]: continue
            year_prefix = row[0][:2] 
            # Bóc tách chính xác tháng, loại bỏ phần năm (/2026)
            month_part = target_ky_luong.replace("Tháng ", "").split('/')[0]
            new_id = f"{year_prefix}{month_part}-{stt:02d}" 
            
            if row[0] != new_id:
                sheet_budget.update_cell(original_idx, 1, f"'{new_id}")

# --- 4. LOGIC HANDLERS ---

def main_menu():
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    btn_check = types.KeyboardButton('📊 Báo Cáo Tài Chính')
    btn_budget = types.KeyboardButton('💸 Tình Hình Thu Chi') 
    btn_stats = types.KeyboardButton('📈 Thống Kê & Mục Tiêu') # Nút mới
    btn_delete = types.KeyboardButton('🗑️ Xoá Khoản Chi') 
    btn_help = types.KeyboardButton('ℹ️ Hướng dẫn')
    markup.add(btn_check, btn_budget, btn_stats, btn_delete, btn_help)
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(message, "🌟 Chào Hoàn! Tôi đã sẵn sàng trợ giúp ông quản lý, theo dõi giờ làm, tiền lương và kế hoạch thu chi.", reply_markup=main_menu())

@bot.message_handler(func=lambda message: message.text == '📊 Báo Cáo Tài Chính' or message.text == '📊 Xem Lương Dự Kiến' or message.text == '/check')
def check_salary(message):
    try:
        now = datetime.now()
        b1_val = sheet_dash.acell('B1').value 
        b2_val = sheet_dash.acell('B2').value 
        d1, m1 = map(int, b1_val.split('/'))
        d2, m2 = map(int, b2_val.split('/'))
        
        y1 = now.year
        y2 = now.year if m2 >= m1 else now.year + 1
        
        start_date = datetime(y1, m1, d1)
        end_date = datetime(y2, m2, d2)

        try:
            cell_tong_luong = sheet_dash.find("Tổng lương thực nhận sau BHXH")
            luong_raw = sheet_dash.cell(cell_tong_luong.row, 2).value
        except gspread.exceptions.CellNotFound:
            luong_raw = "0"

        if now.date() > end_date.date():
            ten_ky_luong = f"Tháng {end_date.month:02d} ({start_date.strftime('%d/%m/%Y')} - {end_date.strftime('%d/%m/%Y')})"
            luong_du_tinh = int(re.sub(r'[^\d]', '', str(luong_raw))) if luong_raw else 0
            
            col_a = sheet_hist.col_values(1)
            next_row = len(col_a) + 1
            row_to_write = next_row
            
            for i, val in enumerate(col_a):
                if val == ten_ky_luong:
                    row_to_write = i + 1
                    break
                    
            sheet_hist.update_cell(row_to_write, 1, ten_ky_luong)
            sheet_hist.update_cell(row_to_write, 2, luong_du_tinh) 
            
            if row_to_write == next_row:
                sheet_hist.update_cell(row_to_write, 5, "Chờ xác nhận ⏳")

            new_start = end_date + timedelta(days=1)
            new_end = new_start + relativedelta(months=1) - timedelta(days=1)
            
            sheet_dash.update_cell(1, 2, new_start.strftime("%d/%m"))
            sheet_dash.update_cell(2, 2, new_end.strftime("%d/%m"))
            
            bot.send_message(message.chat.id, f"🎊 **KẾT THÚC KỲ LƯƠNG!**\n✅ Đã tự động chốt {ten_ky_luong} vào sổ cái. Trạng thái: Chờ ting ting!", parse_mode='Markdown')
            
            start_date, end_date = new_start, new_end
            b2_val = new_end.strftime("%d/%m")
            
            time.sleep(2)
            try:
                cell_tong_luong = sheet_dash.find("Tổng lương thực nhận sau BHXH")
                thuc_nhan = sheet_dash.cell(cell_tong_luong.row, 2).value
            except Exception:
                thuc_nhan = "0 đ"
        else:
            thuc_nhan = luong_raw 

        luong_ky_truoc = sheet_dash.acell('E3').value

        def get_payday(target_month, target_year):
            payday = datetime(target_year, target_month, 10).date()
            if payday.weekday() == 5: 
                payday -= timedelta(days=1)
            elif payday.weekday() == 6: 
                payday += timedelta(days=1)
            return payday

        thang_nay = end_date.month
        thang_truoc = thang_nay - 1 if thang_nay > 1 else 12
        
        payday_truoc = get_payday(end_date.month, end_date.year) 
        
        next_month = end_date.month + 1 if end_date.month < 12 else 1
        next_year = end_date.year if end_date.month < 12 else end_date.year + 1
        payday_nay = get_payday(next_month, next_year) 
        
        delta_chot = (end_date.date() - now.date()).days
        ngay_chot_luong = max(0, delta_chot)
        delta_nhan_nay = (payday_nay - now.date()).days

        try:
            clean_luong_truoc = int(re.sub(r'[^\d]', '', str(luong_ky_truoc))) if luong_ky_truoc else 0
            all_hist = sheet_hist.get_all_values()
            str_thang_truoc_1 = f"Tháng {thang_truoc} "
            str_thang_truoc_2 = f"Tháng 0{thang_truoc} "
            
            for i in range(len(all_hist)-1, 0, -1):
                row = all_hist[i]
                if row[0].startswith(str_thang_truoc_1) or row[0].startswith(str_thang_truoc_2):
                    current_du_tinh_in_hist = int(re.sub(r'[^\d]', '', str(row[1]))) if row[1] else 0
                    if current_du_tinh_in_hist != clean_luong_truoc:
                        sheet_hist.update_cell(i + 1, 2, clean_luong_truoc)
                    break
        except Exception as e:
            pass 

        response = "💰 **BÁO CÁO TÀI CHÍNH**\n━━━━━━━━━━━━━━━━━━\n"
        
        if now.date() <= payday_truoc:
            delta_nhan_truoc = (payday_truoc - now.date()).days
            if delta_nhan_truoc == 0:
                txt_ngay_ve_truoc = f"🎉 **Hôm nay lương về đấy!** ({payday_truoc.strftime('%d/%m/%Y')})"
            else:
                txt_ngay_ve_truoc = f"Còn {delta_nhan_truoc} ngày ({payday_truoc.strftime('%d/%m/%Y')})"
                
            response += (
                f"📦 **Lương Tháng {thang_truoc}:** `{luong_ky_truoc}`\n"
                f"📅 **Ngày lương về:** {txt_ngay_ve_truoc}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
            )

        if ngay_chot_luong == 0:
            txt_chot = f"⚠️ **Hôm nay là hạn chốt sổ công rồi nhé! ({b2_val})**"
        else:
            txt_chot = f"⏳ Còn {ngay_chot_luong} ngày nữa là tới ngày chốt lương! ({b2_val})"

        if delta_nhan_nay == 0:
            txt_du_kien = f"🎉 **Hôm nay nhận lương tháng này rồi!** ({payday_nay.strftime('%d/%m/%Y')})"
        else:
            txt_du_kien = f"Còn {delta_nhan_nay} ngày ({payday_nay.strftime('%d/%m/%Y')})"

        response += (
            f"🏃 **Lương Tháng {thang_nay}:** `{thuc_nhan}`\n"
            f"{txt_chot}\n"
            f"📅 **Dự kiến nhận:** {txt_du_kien}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🚀 *Cố gắng lên, sắp đến ngày 'lúa về' rồi!*"
        )
        bot.send_message(message.chat.id, response, parse_mode='Markdown', reply_markup=main_menu())
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Lỗi: {e}")

# --- HELPER: TẠO BÀN PHÍM CHỌN THÁNG CÓ PHÂN TRANG ---
def get_months_keyboard(months, page, prefix="del", items_per_page=6):
    markup = types.InlineKeyboardMarkup(row_width=2)
    total_pages = max(1, (len(months) - 1) // items_per_page + 1)
    
    start_idx = page * items_per_page
    end_idx = start_idx + items_per_page
    current_months = months[start_idx:end_idx]
    
    for m in current_months:
        month_val = m.replace("Tháng ", "") 
        markup.add(types.InlineKeyboardButton(m, callback_data=f"{prefix}month_{month_val}"))
        
    nav_buttons = []
    if page > 0:
        nav_buttons.append(types.InlineKeyboardButton("⬅️ Trước", callback_data=f"{prefix}page_{page-1}"))
    if page < total_pages - 1:
        nav_buttons.append(types.InlineKeyboardButton("Sau ➡️", callback_data=f"{prefix}page_{page+1}"))
        
    if nav_buttons:
        markup.row(*nav_buttons) 
        
    markup.add(types.InlineKeyboardButton("❌ Huỷ thao tác", callback_data=f"{prefix}cancel"))
    return markup

# --- BÁO CÁO TÌNH HÌNH THU CHI (ĐA LUỒNG LINH HOẠT & PHÂN TRANG) ---
@bot.message_handler(func=lambda message: message.text == '💸 Tình Hình Thu Chi')
def prompt_budget_month(message):
    msg_loading = bot.reply_to(message, "⏳ Đợi em xíu để em tổng hợp các tháng nhé...")
    try:
        all_rows = sheet_budget.get_all_values()
        months = []
        for row in all_rows[1:]:
            if len(row) >= 2 and row[1].startswith("Tháng") and row[1] not in months:
                months.append(row[1])
        
        now = datetime.now()
        current_m_str = f"Tháng {now.month:02d}/{now.year}"
        if current_m_str not in months:
            months.append(current_m_str)

        def sort_key(m_str):
            try:
                m, y = map(int, m_str.replace("Tháng ", "").split('/'))
                return y, m
            except: return 0, 0
        months.sort(key=sort_key)

        page = months.index(current_m_str) // 6 if current_m_str in months else max(0, (len(months) - 1) // 6)
        
        # 💡 Dùng chung bộ bàn phím, chỉ thay đổi prefix là "view"
        markup = get_months_keyboard(months, page, prefix="view")
        bot.edit_message_text("Sếp muốn xem Kế hoạch thu chi của **kỳ lương nào**?", message.chat.id, msg_loading.message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception as e:
        bot.edit_message_text(f"❌ Lỗi: {e}", message.chat.id, msg_loading.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('viewmonth_') or call.data.startswith('viewpage_') or call.data == 'viewcancel')
def handle_inline_view(call):
    bot.answer_callback_query(call.id)
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    
    if call.data == 'viewcancel':
        bot.edit_message_text("❌ **Đã huỷ thao tác xem báo cáo!**", chat_id, msg_id, parse_mode='Markdown')
        return
        
    if call.data.startswith('viewpage_'):
        page = int(call.data.split('_')[1])
        try:
            all_rows = sheet_budget.get_all_values()
            months = []
            for row in all_rows[1:]:
                if len(row) >= 2 and row[1].startswith("Tháng") and row[1] not in months:
                    months.append(row[1])
            
            now = datetime.now()
            current_m_str = f"Tháng {now.month:02d}/{now.year}"
            if current_m_str not in months:
                months.append(current_m_str)

            def sort_key(m_str):
                try:
                    m, y = map(int, m_str.replace("Tháng ", "").split('/'))
                    return y, m
                except: return 0, 0
            months.sort(key=sort_key)
            
            markup = get_months_keyboard(months, page, prefix="view")
            bot.edit_message_text("Sếp muốn xem Kế hoạch thu chi của **kỳ lương nào**?", chat_id, msg_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi chuyển trang: {e}", chat_id, msg_id)
        return

    if call.data.startswith('viewmonth_'):
        month_val = call.data.split('_')[1] 
        bot.edit_message_text(f"⏳ Dạ sếp! Đợi em vài giây để em lôi sổ cái **Tháng {month_val}** ra báo cáo nhé...", chat_id, msg_id, parse_mode='Markdown')
        generate_budget_report(chat_id, month_val)

@bot.message_handler(func=lambda message: re.match(r'(?i)thu chi\s*(t|tháng\s*)(\d{1,2})(?:/|\s+)?(\d{4}|\d{2})?\b', message.text))
def text_budget_report(message):
    match = re.match(r'(?i)thu chi\s*(t|tháng\s*)(\d{1,2})(?:/|\s+)?(\d{4}|\d{2})?\b', message.text)
    if match:
        m_val = int(match.group(2))
        y_val = match.group(3)
        now = datetime.now()
        if y_val:
            y = int(y_val)
            if y < 100: y += 2000
        else:
            y = now.year
            if m_val == 12 and now.month == 1: y -= 1
            elif m_val == 1 and now.month == 12: y += 1
        generate_budget_report(message.chat.id, f"{m_val:02d}/{y}")

def generate_budget_report(chat_id, month_str):
    try:
        m_part, y_part = map(int, month_str.split('/'))
        current_ky_luong = f"Tháng {m_part:02d}/{y_part}" # Đã chuyển tư duy thành Kỳ Chi Tiêu
        now = datetime.now()

        # --- 1. LOGIC VẮT CẦU: Ngân sách tiêu Tháng X = Lương Tháng (X-1) ---
        prev_m = m_part - 1 if m_part > 1 else 12
        prev_y = y_part if m_part > 1 else y_part - 1
        
        luong_thang_truoc = 0
        note_luong = ""

        # Lấy lương tháng trước từ Sổ cái (History)
        all_hist = sheet_hist.get_all_values()
        for row in all_hist[1:]:
            if len(row) > 0 and (row[0].startswith(f"Tháng {prev_m:02d}") or row[0].startswith(f"Tháng {prev_m} ")):
                thuc_nhan_str = row[2] if len(row) > 2 else ""
                du_tinh_str = row[1] if len(row) > 1 else ""
                if thuc_nhan_str and str(thuc_nhan_str).strip() != "":
                    luong_thang_truoc = int(re.sub(r'[^\d]', '', str(thuc_nhan_str)))
                    note_luong = "(Đã thực nhận 💸)"
                else:
                    try: luong_thang_truoc = int(re.sub(r'[^\d]', '', str(du_tinh_str)))
                    except: luong_thang_truoc = 0
                    note_luong = "(Dự kiến từ sổ cái 📦)"
                break
        
        # Nếu Sổ cái chưa có, ngó qua Dashboard xem có đang cày cuốc không
        if luong_thang_truoc == 0:
            b2_val = sheet_dash.acell('B2').value
            _, m_dash = map(int, b2_val.split('/'))
            if prev_m == m_dash and prev_y == now.year:
                try:
                    cell_tong_luong = sheet_dash.find("Tổng lương thực nhận sau BHXH")
                    luong_raw = sheet_dash.cell(cell_tong_luong.row, 2).value
                    luong_thang_truoc = int(re.sub(r'[^\d]', '', str(luong_raw))) if luong_raw else 0
                    note_luong = "(Đang cày cuốc 🏃)"
                except: pass
            else:
                note_luong = "(Chưa có dữ liệu lương ⏳)"

        # Đọc Budget Sheet lấy danh sách dự chi của tháng hiện tại
        all_rows = sheet_budget.get_all_values()
        danh_sach_chi = []
        tong_du_chi = 0
        da_thanh_toan = 0

        for row in all_rows[1:]:
            if len(row) >= 5 and row[1] == current_ky_luong:
                m_id = row[0].replace("'", "")
                ten = row[2]
                try: tien = int(re.sub(r'[^\d]', '', str(row[3])))
                except: tien = 0
                trang_thai = row[4]

                tong_du_chi += tien
                if "✅" in trang_thai or "xong" in trang_thai.lower():
                    da_thanh_toan += tien
                    icon = "🟩"
                else:
                    icon = "🟥"
                danh_sach_chi.append(f"{icon} `[{m_id}]` {ten}: `{format_vnd(tien)} đ` ({trang_thai})")

        # --- 2. LOGIC DÒNG TIỀN THỰC TẾ (ĐÃ FIX PHÂN BIỆT THỜI GIAN) ---
        # Ngày kích hoạt ngân sách này (Mùng 10 của tháng m_part)
        payday_start = datetime(y_part, m_part, 10).date()
        if payday_start.weekday() == 5: payday_start -= timedelta(days=1)
        elif payday_start.weekday() == 6: payday_start += timedelta(days=1)

        # Ngày kết thúc ngân sách này (Mùng 10 của tháng sau)
        pm_end = m_part + 1 if m_part < 12 else 1
        py_end = y_part if m_part < 12 else y_part + 1
        payday_end = datetime(py_end, pm_end, 10).date()
        if payday_end.weekday() == 5: payday_end -= timedelta(days=1)
        elif payday_end.weekday() == 6: payday_end += timedelta(days=1)

        tien_tu_do = luong_thang_truoc - tong_du_chi

        # Format Message hiển thị
        response = f"💸 **KẾ HOẠCH CHI TIÊU - NGÂN SÁCH THÁNG {m_part:02d}/{y_part}**\n━━━━━━━━━━━━━━━━━━\n"
        response += f"💵 **Vốn từ Kỳ Lương T{prev_m:02d}:** `{format_vnd(luong_thang_truoc)} đ` {note_luong}\n\n"

        if danh_sach_chi:
            response += "📝 **CÁC KHOẢN DỰ CHI:**\n" + "\n".join(danh_sach_chi) + "\n"
        else:
            response += "📝 **CÁC KHOẢN DỰ CHI:**\nChưa có kế hoạch chi tiêu nào.\n"
        
        response += "━━━━━━━━━━━━━━━━━━\n"
        response += f"➖ Tổng dự chi T{m_part}: `{format_vnd(tong_du_chi)} đ`\n"
        response += f"➖ Đã thanh toán: `{format_vnd(da_thanh_toan)} đ`\n\n"
        response += f"💰 **TIỀN TỰ DO CÒN LẠI:** **`{format_vnd(tien_tu_do)} đ`**\n"

        # Đánh giá trạng thái thời gian thông minh
        if now.date() < payday_start:
            # 1. KỲ NGÂN SÁCH TƯƠNG LAI
            total_days = (payday_end - payday_start).days
            if tien_tu_do >= 0:
                muc_tieu = tien_tu_do // total_days
                response += f"*(⏳ Ngân sách này sẽ kích hoạt vào {payday_start.strftime('%d/%m')} -> Mức tiêu dự kiến: **{format_vnd(muc_tieu)} đ/ngày**)*"
            else:
                response += "*(⚠️ BÁO ĐỘNG: Quỹ chi tiêu tương lai đang bị âm tiền!)*"
                
        elif payday_start <= now.date() < payday_end:
            # 2. KỲ NGÂN SÁCH HIỆN TẠI ĐANG TIÊU (ĐA FIX CHỐT CỨNG HẠN MỨC GỐC)
            total_days_in_period = (payday_end - payday_start).days # Tổng số ngày của cả kỳ (VD: 31 ngày)
            delta_nhan_nay = (payday_end - now.date()).days # Số ngày còn lại thực tế
            
            if tien_tu_do >= 0:
                # Tính hạn mức gốc cố định dựa trên tổng số ngày ban đầu của kỳ
                muc_tieu_goc = tien_tu_do // total_days_in_period
                
                # Tính toán mức tiêu thực tế dựa trên số tiền còn lại chia cho số ngày còn lại (để sếp biết thực trạng)
                muc_tieu_thuc_te = tien_tu_do // delta_nhan_nay
                
                response += f"*(💡 Mốc tiêu vặt an toàn cố định của kỳ này là: **{format_vnd(muc_tieu_goc)} đ/ngày**)*\n"
                
                # Cảnh báo thông minh nếu sếp đang tiêu quá tay khiến hạn mức thực tế bị kéo tụt xuống
                if muc_tieu_thuc_te < muc_tieu_goc:
                    response += f"*(⚠️ Sếp ơi, những ngày qua tiêu hơi lẹm rồi đấy! Hạn mức thực tế còn lại chỉ là: **{format_vnd(muc_tieu_thuc_te)} đ/ngày** thôi, thắt lưng buộc bụng lại nhé!)*"
                else:
                    response += f"*(🎉 Phong độ tốt! Hạn mức thực tế còn lại của sếp vẫn đang ở mức an toàn: **{format_vnd(muc_tieu_thuc_te)} đ/ngày**)*"
            else:
                response += "*(⚠️ BÁO ĐỘNG ĐỎ: Quỹ chi tiêu tháng này đang vượt mức lương sếp ơi!)*"
                
        else:
            # 3. KỲ NGÂN SÁCH TRONG QUÁ KHỨ
            response += "*(🎉 Kỳ ngân sách này đã qua ngày thanh toán!)*"

        bot.send_message(chat_id, response, parse_mode='Markdown')
    except Exception as e:
        bot.send_message(chat_id, f"❌ Lỗi tải báo cáo thu chi: {e}")

        
# --- WIZARD XOÁ KHOẢN CHI ---
@bot.message_handler(func=lambda message: 'xoá' in message.text.lower() or 'xóa' in message.text.lower())
def delete_process(message):
    text = message.text.strip().lower()
    
    if 'xoá khoản chi' in text or 'xóa khoản chi' in text:
        msg_loading = bot.reply_to(message, "⏳ Đợi em quét sổ xem có những tháng nào nhé...")
        try:
            all_rows = sheet_budget.get_all_values()
            months = []
            for row in all_rows[1:]:
                if len(row) >= 2 and row[1].startswith("Tháng") and row[1] not in months:
                    months.append(row[1])
            
            if not months:
                bot.edit_message_text("Bảng thu chi đang trống trơn, không có khoản nào để xoá sếp ơi!", message.chat.id, msg_loading.message_id)
                return
            
            def sort_key(m_str):
                try:
                    m, y = map(int, m_str.replace("Tháng ", "").split('/'))
                    return y, m
                except: return 0, 0
            months.sort(key=sort_key)

            now = datetime.now()
            current_m_str = f"Tháng {now.month:02d}/{now.year}"
            page = months.index(current_m_str) // 6 if current_m_str in months else max(0, (len(months) - 1) // 6)
                
            markup = get_months_keyboard(months, page, prefix="del")
            
            bot.edit_message_text("Sếp muốn xoá khoản chi của **kỳ lương nào**?\n*(Hoặc gõ trực tiếp `Xoá [Mã ID]` nếu khoản ở trang quá xa)*", message.chat.id, msg_loading.message_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi: {e}", message.chat.id, msg_loading.message_id)
        return

    if text == '🗑️ xoá ngày nhầm' or 'xoá ngày nhầm' in text or 'xóa ngày nhầm' in text:
        bot.reply_to(message, "💡 **Cách xoá ngày công:** Nhắn: `Xoá [Ngày/Tháng]` (VD: `Xoá 12/4`)\n💡 **Cách xoá khoản chi:** Nhắn: `Xoá [Mã ID]` (VD: `Xoá 2606-01`)", parse_mode='Markdown')
        return

    id_match = re.search(r'(\d{4}-?\d{2})', text)
    if id_match:
        try:
            target_id = id_match.group(1)
            if '-' not in target_id: target_id = f"{target_id[:4]}-{target_id[4:]}"
            
            all_rows = sheet_budget.get_all_values()
            row_index = -1
            target_ky_luong = ""
            
            for i, row in enumerate(all_rows):
                if len(row) > 0 and row[0].replace("'", "") == target_id:
                    row_index = i + 1
                    target_ky_luong = row[1]
                    break
            
            if row_index == -1:
                bot.reply_to(message, f"❓ Không tìm thấy mã khoản chi `{target_id}` để xoá.")
            else:
                ten_khoan_chi_cu = all_rows[row_index-1][2]
                sheet_budget.delete_rows(row_index)
                reindex_budget_sheet(target_ky_luong) 
                sheet_budget.sort((1, 'asc'), range='A2:F1000') 
                bot.reply_to(message, f"🗑️ Đã xoá khoản chi **{ten_khoan_chi_cu}** `{target_id}`.\n✨ Số thứ tự các mã ID còn lại đã được tự động sắp xếp cuốn chiếu gọn gàng!", parse_mode='Markdown')
            return
        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi khi xoá khoản chi: {e}")
            return

    try:
        now = datetime.now()
        date_match = re.search(r'(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?', text)
        
        if 'hôm nay' in text or 'nay' in text:
            dt_obj = datetime(now.year, now.month, now.day)
        elif date_match:
            d, m, y = date_match.group(1), date_match.group(2), date_match.group(3)
            y = f"20{y}" if y and len(y) == 2 else (y if y else str(now.year))
            dt_obj = datetime(int(y), int(m), int(d))
        else:
            bot.reply_to(message, "⚠️ Ông muốn xoá ngày nào? Nhớ kèm ngày nhé. VD: `Xoá 15/4`")
            return

        target_date_str = dt_obj.strftime("%d/%m/%Y")
        
        all_dates = sheet_data.col_values(1)
        row_index = -1
        for i, d_str in enumerate(all_dates):
            if not d_str or i < 2: continue
            try:
                for fmt in ("%d/%m/%Y", "%d/%m/%y", "%d/%m"):
                    try:
                        clean_d = d_str.split()[0]
                        if datetime.strptime(clean_d, fmt).date() == dt_obj.date():
                            row_index = i + 1; break
                    except: continue
                if row_index != -1: break
            except: continue

        if row_index == -1:
            bot.reply_to(message, f"❓ Không tìm thấy dữ liệu ngày {dt_obj.strftime('%d/%m')} để xoá.")
        else:
            sheet_data.delete_rows(row_index)
            sheet_data.sort((1, 'asc'), range='A3:I1000')
            bot.reply_to(message, f"🗑️ Đã xoá sạch dòng dữ liệu ngày **{dt_obj.strftime('%d/%m/%Y')}**.\n✨ Bảng tính đã được dọn dẹp và sắp xếp lại!", parse_mode='Markdown')

    except Exception as e:
        bot.reply_to(message, f"❌ Lỗi khi xoá: {e}")

@bot.message_handler(func=lambda message: re.match(r'(?i)lương thực nhận\s*(tháng|t)\s*\d+', message.text))
def confirm_actual_salary(message):
    try:
        text = message.text.lower()
        
        # Bắt cả chữ "tháng" lẫn chữ "t"
        month_match = re.search(r'(?:tháng|t)\s*(\d{1,2})', text)
        if not month_match: return
        target_month = int(month_match.group(1))
        
        amount_str = text.split(':')[-1].strip() if ':' in text else text[month_match.end():].strip()
        is_clear = amount_str in ['0', 'xóa', 'xoá', 'clear', 'trống']
        
        actual_money = 0
        if not is_clear:
            actual_money = parse_money(amount_str)

        all_rows = sheet_hist.get_all_values()
        target_row = -1
        for i in range(1, len(all_rows)):
            row = all_rows[i]
            if row[0].startswith(f"Tháng {target_month} ") or row[0].startswith(f"Tháng 0{target_month} "):
                target_row = i + 1
                break
        
        if target_row != -1:
            if is_clear:
                sheet_hist.update_cell(target_row, 3, "")
                sheet_hist.update_cell(target_row, 5, "Chờ xác nhận ⏳")
                msg = f"🧹 Đã xóa lương thực nhận Tháng {target_month}."
            else:
                sheet_hist.update_cell(target_row, 3, actual_money)
                now = datetime.now()
                payday_month = target_month + 1 if target_month < 12 else 1
                payday_year = now.year if target_month < 12 else now.year + 1
                payday = datetime(payday_year, payday_month, 10).date()
                if payday.weekday() == 5: payday -= timedelta(days=1)
                elif payday.weekday() == 6: payday += timedelta(days=1)
                
                trang_thai = "Đã xong ✅" if now.date() >= payday else "Chờ mùng 10 ting ting ⏳"
                sheet_hist.update_cell(target_row, 5, trang_thai)
                msg = f"✅ Đã cập nhật lương Tháng {target_month}."
        else:
            if not is_clear:
                now = datetime.now()
                end_year = now.year - 1 if target_month > now.month + 3 else now.year
                if target_month == 1:
                    start_month = 12; start_year = end_year - 1
                else:
                    start_month = target_month - 1; start_year = end_year
                start_str = f"26/{start_month:02d}/{start_year}"
                end_str = f"25/{target_month:02d}/{end_year}"
                str_month = f"{target_month:02d}"
                ten_ky_luong = f"Tháng {str_month} ({start_str} - {end_str})"
                
                new_row = [ten_ky_luong, 0, actual_money, "", "Đã xong ✅"]
                sheet_hist.append_row(new_row)
                msg = f"📝 Đã tạo mới và chốt sổ:\n`{ten_ky_luong}`\n(Lương dự tính mặc định: 0 đ)"
            else:
                msg = f"⚠️ Không tìm thấy Tháng {target_month} để xóa."

        total_rows = len(sheet_hist.get_all_values())
        if total_rows >= 2:
            sheet_hist.sort((1, 'asc'), range=f'A2:E{total_rows}')
        
        bot.reply_to(message, msg + "\n✨ Sổ cái đã được đồng bộ và sắp xếp lại!")
    except Exception as e:
        bot.reply_to(message, f"❌ Lỗi: {e}")

# --- MENU THỐNG KÊ ĐA CHIỀU & MỤC TIÊU ---
@bot.message_handler(func=lambda message: message.text == '📈 Thống Kê & Mục Tiêu')
def show_stats_menu(message):
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn_thang = types.InlineKeyboardButton("📅 Thống kê theo Tháng", callback_data="stats_list_month") # Nút Tháng đã trở lại
    btn_nam = types.InlineKeyboardButton(f"📆 Thống kê Năm nay ({datetime.now().year})", callback_data=f"stats_year_{datetime.now().year}")
    btn_hash = types.InlineKeyboardButton("🎯 Thống kê Mục tiêu & Hashtag", callback_data="stats_list_hash")
    btn_cancel = types.InlineKeyboardButton("❌ Huỷ", callback_data="stats_cancel")
    markup.add(btn_thang, btn_nam, btn_hash, btn_cancel)
    bot.reply_to(message, "📊 Sếp muốn xuất báo cáo thống kê theo dạng nào?", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('stats_') or call.data.startswith('view_hash_') or call.data.startswith('stmonth_'))
def handle_stats(call):
    bot.answer_callback_query(call.id)
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    
    if call.data == 'stats_cancel':
        bot.edit_message_text("❌ **Đã huỷ menu thống kê!**", chat_id, msg_id, parse_mode='Markdown')
        return
        
    # 1. THỐNG KÊ TỔNG NĂM (Đã bỏ dòng "Giữ lại được")
    if call.data.startswith('stats_year_'):
        target_year = call.data.split('_')[2]
        bot.edit_message_text(f"⏳ Đang tổng hợp dữ liệu thu chi cả năm {target_year}...", chat_id, msg_id)
        try:
            all_hist = sheet_hist.get_all_values()
            tong_thu = 0
            for row in all_hist[1:]:
                if len(row) > 0 and str(target_year) in row[0]:
                    tien_str = row[2] if len(row) > 2 and row[2].strip() else (row[1] if len(row) > 1 else "0")
                    try: tong_thu += int(re.sub(r'[^\d]', '', str(tien_str)))
                    except: pass
                    
            all_budget = sheet_budget.get_all_values()
            tong_chi_thuc = 0
            for row in all_budget[1:]:
                if len(row) >= 5 and f"/{target_year}" in row[1]:
                    if "✅" in row[4] or "xong" in row[4].lower():
                        try: tong_chi_thuc += int(re.sub(r'[^\d]', '', str(row[3])))
                        except: pass
            
            msg = f"📆 **BỨC TRANH TÀI CHÍNH NĂM {target_year}**\n━━━━━━━━━━━━━━━━━━\n"
            msg += f"💵 **Tổng cày cuốc:** `{format_vnd(tong_thu)} đ`\n"
            msg += f"💸 **Đã thực chi:** `{format_vnd(tong_chi_thuc)} đ`\n"
            
            bot.edit_message_text(msg, chat_id, msg_id, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi tính toán năm: {e}", chat_id, msg_id)

    # 1.5. MENU LỰA CHỌN THÁNG
    elif call.data == 'stats_list_month':
        bot.edit_message_text("⏳ Đang tải danh sách các tháng...", chat_id, msg_id)
        try:
            all_rows = sheet_budget.get_all_values()
            months = list(set([row[1] for row in all_rows[1:] if len(row) >= 2 and row[1].startswith("Tháng")]))
            
            def sort_key(m_str):
                try:
                    m, y = map(int, m_str.replace("Tháng ", "").split('/'))
                    return y, m
                except: return 0, 0
            months.sort(key=sort_key, reverse=True)
            
            if not months:
                bot.edit_message_text("⚠️ Chưa có dữ liệu tháng nào trong sổ!", chat_id, msg_id)
                return
                
            markup = types.InlineKeyboardMarkup(row_width=3)
            buttons = [types.InlineKeyboardButton(m.replace("Tháng ", ""), callback_data=f"stmonth_{m.replace('Tháng ', '')}") for m in months[:12]]
            markup.add(*buttons)
            markup.add(types.InlineKeyboardButton("❌ Huỷ", callback_data="stats_cancel"))
            
            bot.edit_message_text("📅 **Chọn tháng sếp muốn xem tổng quan:**", chat_id, msg_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi tải danh sách tháng: {e}", chat_id, msg_id)

    # 1.6. XỬ LÝ BÁO CÁO THÁNG
    elif call.data.startswith('stmonth_'):
        m_val = call.data.replace('stmonth_', '')
        target_ky = f"Tháng {m_val}"
        bot.edit_message_text(f"⏳ Đang tổng hợp dữ liệu **{target_ky}**...", chat_id, msg_id, parse_mode='Markdown')
        try:
            all_hist = sheet_hist.get_all_values()
            tong_thu = 0
            for row in all_hist[1:]:
                if row[0].startswith(target_ky) or row[0].startswith(target_ky.replace("Tháng ", "Tháng 0")):
                    tien_str = row[2] if len(row) > 2 and row[2].strip() else (row[1] if len(row) > 1 else "0")
                    try: tong_thu = int(re.sub(r'[^\d]', '', str(tien_str)))
                    except: pass
                    break
                    
            all_budget = sheet_budget.get_all_values()
            tong_chi = 0
            for row in all_budget[1:]:
                if len(row) >= 5 and row[1] == target_ky:
                    if "✅" in row[4] or "xong" in row[4].lower():
                        try: tong_chi += int(re.sub(r'[^\d]', '', str(row[3])))
                        except: pass
            
            msg = f"📅 **THỐNG KÊ {target_ky}**\n━━━━━━━━━━━━━━━━━━\n"
            msg += f"💵 **Thu nhập:** `{format_vnd(tong_thu)} đ`\n"
            msg += f"💸 **Đã thực chi:** `{format_vnd(tong_chi)} đ`\n"
            bot.edit_message_text(msg, chat_id, msg_id, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi báo cáo tháng: {e}", chat_id, msg_id)
            
    # 2. LIỆT KÊ CÁC HASHTAG TỪ CẢ GOALS VÀ BUDGET
    elif call.data == 'stats_list_hash':
        bot.edit_message_text("⏳ Đang quét sổ cái tìm các Hashtag sếp đã đặt ra...", chat_id, msg_id)
        try:
            all_goals = sheet_goals.get_all_values()
            hash_goals = [row[0].strip() for row in all_goals[1:] if len(row) > 0 and row[0].strip().startswith('#')]
            
            all_budget = sheet_budget.get_all_values()
            hash_budget = [row[5].strip() for row in all_budget[1:] if len(row) > 5 and row[5].strip().startswith('#')]
            
            # Gộp và lọc trùng lặp
            hashtags = list(set(hash_goals + hash_budget))
            
            if not hashtags:
                bot.edit_message_text("⚠️ Sổ của sếp chưa có Hashtag nào cả!", chat_id, msg_id)
                return
                
            markup = types.InlineKeyboardMarkup(row_width=2)
            for ht in hashtags:
                markup.add(types.InlineKeyboardButton(ht, callback_data=f"view_hash_{ht}"))
            markup.add(types.InlineKeyboardButton("❌ Huỷ", callback_data="stats_cancel"))
            
            bot.edit_message_text("🎯 **Chọn Hashtag/Mục tiêu sếp muốn xem tiến độ:**", chat_id, msg_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi lấy danh sách Hashtag: {e}", chat_id, msg_id)
            
    # 3. THỐNG KÊ HASHTAG THÔNG MINH (XỬ LÝ ĐƯỢC #KHAC VÀ SỬA LỖI MARKDOWN)
    elif call.data.startswith('view_hash_'):
        target_hash = call.data.replace('view_hash_', '')
        
        bot.edit_message_text(f"⏳ Đang tính toán dữ liệu thu chi cho hashtag...", chat_id, msg_id)
        try:
            # Lấy thông số từ bảng Goals
            all_goals = sheet_goals.get_all_values()
            muc_tieu_tien = 0
            ten_muc_tieu = ""
            for row in all_goals[1:]:
                if len(row) > 2 and row[0].strip().lower() == target_hash.lower():
                    ten_muc_tieu = row[1]
                    try: muc_tieu_tien = int(re.sub(r'[^\d]', '', str(row[2])))
                    except: pass
                    break
                    
            # Cộng dồn tiền đã THỰC CHI từ bảng Budget
            all_budget = sheet_budget.get_all_values()
            # --- CỘNG DỒN TIỀN VÀ TÍNH PHẦN TRĂM ---
            da_gom = 0
            for row in all_budget[1:]:
                if len(row) >= 6 and target_hash.lower() in row[5].lower():
                    if "✅" in row[4] or "xong" in row[4].lower():
                        try: da_gom += int(re.sub(r'[^\d]', '', str(row[3])))
                        except: pass

            # --- TÍNH PHẦN TRĂM MỘT CÁCH AN TOÀN ---
            percent = 0 # KHAI BÁO BIẾN TRƯỚC ĐỂ TRÁNH LỖI UNBOUND
            if muc_tieu_tien > 0:
                percent = min(100, int((da_gom / muc_tieu_tien) * 100))
                
                # CHỈ CẬP NHẬT TRẠNG THÁI NẾU CÓ MỤC TIÊU CỤ THỂ
                if percent >= 100:
                    for i, row in enumerate(all_goals[1:], start=2):
                        if row[0].strip().lower() == target_hash.lower():
                            sheet_goals.update_cell(i, 4, "✅ Đã xong")
                            break
            
            # Fix lỗi Markdown: Sử dụng thẻ code backtick (`) thay vì in đậm để bảo vệ dấu gạch dưới
            msg = f"🏷️ **THỐNG KÊ HASHTAG:** `{target_hash}`\n━━━━━━━━━━━━━━━━━━\n"
            
            if muc_tieu_tien > 0:
                # TRƯỜNG HỢP 1: LÀ MỘT MỤC TIÊU CÓ ĐÍCH ĐẾN (VD: #mua_pc)
                percent = min(100, int((da_gom / muc_tieu_tien) * 100))
                filled = percent // 10
                empty = 10 - filled
                bar = f"[{'▓' * filled}{'░' * empty}]"
                con_thieu = muc_tieu_tien - da_gom
                
                safe_ten = ten_muc_tieu.replace('_', '\\_') # Bảo vệ tên nếu lỡ có gạch dưới
                
                msg += f"📝 **Tên dự án:** {safe_ten}\n"
                msg += f"💰 **Vốn cần thiết:** `{format_vnd(muc_tieu_tien)} đ`\n"
                msg += f"✅ **Đã rót vào:** `{format_vnd(da_gom)} đ`\n"
                msg += f"🚀 **Tiến độ:** {bar} **{percent}%**\n\n"
                
                if con_thieu > 0:
                    msg += f"*(Còn thiếu `{format_vnd(con_thieu)} đ` nữa là kết thúc dự án!)*"
                else:
                    msg += "*(🎉 BINGO! Dự án đã hoàn tất giải ngân!)*"
            else:
                # TRƯỜNG HỢP 2: LÀ CHI TIÊU TỰ DO / PHÁT SINH (VD: #khac, #Spay)
                msg += "*(Đây là hạng mục phân loại chi tiêu, không có hạn mức mục tiêu cụ thể)*\n\n"
                msg += f"💸 **Tổng tiền đã chi cho `{target_hash}`:**\n"
                msg += f"👉 **`{format_vnd(da_gom)} đ`**\n"
                
            bot.edit_message_text(msg, chat_id, msg_id, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi xuất báo cáo Hashtag: {e}", chat_id, msg_id)


@bot.message_handler(func=lambda message: True)
def process_input(message):
    original_text = message.text
    
    # --- FIX BUG KHOẢNG TRẮNG TIỀN TỆ ---
    # Tự động "hút dính" các từ chỉ tiền tệ vào nhau (Thêm \b để chặn bot hút nhầm vào chữ cái đầu của từ khác)
    original_text = re.sub(r'(\d+)\s+(tỷ|ty|tr|củ|cu|lít|lit|loét|k|đ|d|vnd)\b', r'\1\2', original_text, flags=re.IGNORECASE)
    original_text = re.sub(r'\b(tỷ|ty|tr|củ|cu|lít|lit|loét|k)\s+(rưỡi|ruoi|\d+)\b', r'\1\2', original_text, flags=re.IGNORECASE)
    
    text = original_text.lower().strip() 
    
    if 'hướng dẫn' in text:
        guide = (
            "📖 **BÍ KÍP SỬ DỤNG TRỢ LÝ JOHNNY** 📖\n\n"
            "⏰ **1. CHẤM CÔNG & LỊCH TRÌNH**\n"
            "🔹 **Báo giờ làm:** `[ngày] [giờ] đi [giờ] về`\n"
            "👉 *VD:* `8h đi 17h30 về` hoặc `15/4 8h đi`\n"
            "🔹 **Thêm/Xóa Ghi chú:** `note: [nội dung]` (Để xóa gõ: `note: xoá`)\n"
            "🔹 **Báo nghỉ:** `[ngày] nghỉ phép / nghỉ lễ: [lý do]`\n"
            "👉 *VD:* `12/4 nghỉ phép năm: Đi khám bệnh`\n"
            "🔹 **Xóa nguyên ngày:** `xoá [ngày/tháng]` (VD: `xoá 12/4`)\n\n"
            
            "💰 **2. QUẢN LÝ LƯƠNG BỔNG**\n"
            "🔹 **Chốt/Sửa lương:** `lương thực nhận t[X]: [số tiền]`\n"
            "👉 *VD:* `lương thực nhận t5: 10 củ rưỡi`\n"
            "🔹 **Xóa mức lương:** `lương thực nhận t[X]: 0` (hoặc gõ chữ `xoá`)\n\n"
            
            "💸 **3. SỔ SÁCH THU CHI (QUẢN LÝ THEO MÃ ID)**\n"
            "*(💡 Hỗ trợ đọc tiền lóng: `k`, `lít/loét`, `củ/tr`, `tỷ`, `rưỡi`...)*\n"
            "🔹 **Thêm dự chi:** `dự chi t[X] [tên khoản] [#hashtag] [số tiền]`\n"
            "👉 *VD:* `dự chi t6 tiền mạng 3 lít` hoặc `dự chi t7 Trả góp #dieuhoa 2tr`\n"
            "🔹 **Sửa khoản chi:** `sửa [mã ID] thành [tên mới] [số tiền mới]`\n"
            "👉 *VD:* `sửa 2606-01 thành Tiền điện 1 củ`\n"
            "🔹 **Gạch nợ (Đã chi):** `xong [mã ID]` hoặc `đã chi [mã ID]`\n"
            "🔹 **Xoá khoản chi:** `xoá [mã ID]` (Hoặc dùng Nút Menu)\n\n"
            
            "🎯 **4. QUẢN LÝ MỤC TIÊU (GOALS)**\n"
            "🔹 **Tạo/Sửa mục tiêu:** `mục tiêu [#hashtag] [số tiền] [Tên dự án]`\n"
            "👉 *VD:* `mục tiêu #mua_pc 30tr Quỹ tiết kiệm mua PC`\n\n"
            
            "🎮 **5. MENU NÚT BẤM (Gõ `/start` nếu bị ẩn)**\n"
            "📊 **Báo Cáo Tài Chính:** Xem tiến độ cày cuốc, đếm ngược ngày lương về.\n"
            "💸 **Tình Hình Thu Chi:** Xem chi tiết dự chi, tiền tự do (có phân trang).\n"
            "📈 **Thống Kê & Mục Tiêu:** Xem tổng kết Thu/Chi cả năm và check % tiến độ hoàn thành Mục Tiêu.\n"
            "🗑️ **Xoá Khoản Chi:** Giao diện bấm nút lật trang để xóa siêu nhanh."
        )
        bot.reply_to(message, guide, parse_mode='Markdown')
        return
    
    # REGEX 0: QUẢN LÝ MỤC TIÊU (GOALS)
    if text.startswith('mục tiêu') or text.startswith('muc tieu'):
        try:
            hash_match = re.search(r'(#\w+)', original_text)
            if not hash_match:
                bot.reply_to(message, "⚠️ Sếp chưa gắn hashtag cho mục tiêu rồi. VD: `Mục tiêu #PC 20tr Build máy mới`")
                return
            
            hashtag = hash_match.group(1)
            # Lọc bỏ chữ "mục tiêu" và "hashtag" để lấy phần lõi
            clean_txt = re.sub(r'(?i)mục tiêu|muc tieu', '', original_text).replace(hashtag, '').strip()
            
            # Quét từng từ trong câu để tìm số tiền (Bất kể ở giữa hay cuối câu)
            words = clean_txt.split()
            money_val = 0
            money_words = ""
            for word in words:
                val = parse_money(word)
                if val > 0:
                    money_val = val
                    money_words = word
                    break # Tìm thấy tiền là dừng quét luôn
            
            # Tách tên mục tiêu bằng cách rút ruột số tiền ra khỏi câu
            if money_val > 0:
                ten_muc_tieu = clean_txt.replace(money_words, '', 1).strip()
                ten_muc_tieu = re.sub(r'\s+', ' ', ten_muc_tieu) # Dọn khoảng trắng thừa
            else:
                ten_muc_tieu = clean_txt
                
            if not ten_muc_tieu and money_val == 0:
                bot.reply_to(message, "⚠️ Sếp nhập thiếu tên hoặc số tiền rồi.")
                return

            all_goals = sheet_goals.get_all_values()
            row_idx = -1
            for i, row in enumerate(all_goals):
                if len(row) > 0 and row[0].strip().lower() == hashtag.lower():
                    row_idx = i + 1; break
                    
            if row_idx == -1:
                if money_val == 0:
                    bot.reply_to(message, "⚠️ Mục tiêu mới cần có số tiền. VD: `mục tiêu #PC 20tr`")
                    return
                sheet_goals.append_row([hashtag, ten_muc_tieu, money_val, "🏃 Đang chạy"])
                # FIX BỌC BACKTICK CHO HASHTAG Ở ĐÂY
                bot.reply_to(message, f"🎯 **ĐÃ TẠO MỤC TIÊU MỚI!**\n🏷️ Hashtag: `{hashtag}`\n📝 Tên: {ten_muc_tieu}\n💰 Mục tiêu: `{format_vnd(money_val)} đ`", parse_mode='Markdown')
            else:
                if ten_muc_tieu: sheet_goals.update_cell(row_idx, 2, ten_muc_tieu)
                if money_val > 0: sheet_goals.update_cell(row_idx, 3, money_val)
                sheet_goals.update_cell(row_idx, 4, "🏃 Đang chạy")
                # FIX BỌC BACKTICK CHO HASHTAG Ở ĐÂY
                bot.reply_to(message, f"✏️ **ĐÃ CẬP NHẬT MỤC TIÊU `{hashtag}`!**\n📝 Tên mới: {ten_muc_tieu if ten_muc_tieu else 'Giữ nguyên'}\n💰 Tiền mới: `{format_vnd(money_val)} đ`" if money_val>0 else "Giữ nguyên", parse_mode='Markdown')
            return
        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi ghi mục tiêu: {e}")
            return

    # REGEX 1: THÊM KHOẢN CHI MỚI
    if text.startswith('dự chi') or text.startswith('du chi'):
        try:
            # Nâng cấp Regex: Bắt cả tháng và năm (tuỳ chọn). VD: t7, tháng 7, t7/2028, t7 2028
            month_match = re.search(r'(?:t|tháng\s*)(\d{1,2})(?:/|\s+)?(\d{4}|\d{2})?\b', text)
            if not month_match:
                bot.reply_to(message, "⚠️ Gõ thiếu tháng rồi sếp ơi! VD: `dự chi t6 góp điều hoà 2tr4` hoặc `dự chi t7/2028 mua xe 100tr`")
                return
            
            m_val = int(month_match.group(1))
            year_val = month_match.group(2)
            
            now = datetime.now()
            # Xử lý Logic Năm linh hoạt
            if year_val:
                y = int(year_val)
                if y < 100: y += 2000 # Nếu sếp gõ t7/28 thì tự hiểu là 2028
            else:
                y = now.year
                # Tự suy luận năm nếu không gõ (như lúc giao thừa)
                if m_val == 12 and now.month == 1: y -= 1
                elif m_val == 1 and now.month == 12: y += 1
            
            target_ky_luong = f"Tháng {m_val:02d}/{y}"

            # --- MẮT THẦN QUÉT TIỀN THÔNG MINH ---
            words = text.split()
            money_val = 0
            money_words = ""
            # Quét ngược từ cuối câu lên để ưu tiên chộp số tiền (Tránh nhầm với số trong tên khoản chi như "đợt 1")
            for word in reversed(words):
                val = parse_money(word)
                if val > 0:
                    money_val = val
                    money_words = word
                    break
                    
            if money_val == 0:
                bot.reply_to(message, "⚠️ Không nhận diện được số tiền trong câu lệnh của sếp.")
                return

            # Cắt phần ngày tháng và số tiền ra để lấy Tên khoản chi nguyên chất
            clean_text = original_text
            
            # 1. Bỏ chữ "dự chi" (bất chấp hoa thường)
            clean_text = re.sub(r'(?i)dự chi\s*', '', clean_text)
            
            # 2. Xoá sạch cụm thời gian (t8, T8, Tháng 7, tháng 08/2028, v.v.)
            clean_text = re.sub(r'(?i)(?:t|tháng\s*)\d{1,2}(?:/|\s+)?(?:\d{4}|\d{2})?\b', '', clean_text, count=1)

            # --- BÓC TÁCH HASHTAG ---
            hashtag = ""
            hashtag_match = re.search(r'#\w+', clean_text)
            if hashtag_match:
                hashtag = hashtag_match.group(0) # Lấy được #tiet_kiem_mua_pc
                # Xóa hashtag khỏi tên khoản chi cho đỡ rác
                clean_text = clean_text.replace(hashtag, '')
            
            # 3. Tách lấy tên khoản chi và gọt bỏ số tiền ở cuối câu
            words = clean_text.strip().split()
            ten_khoan_chi = " ".join(words[:-1]).strip()
            
            # --- BÓC TÁCH HASHTAG TỪ TÊN KHOẢN CHI ---
            hashtag = ""
            hashtag_match = re.search(r'(#\w+)', original_text)
            if hashtag_match:
                hashtag = hashtag_match.group(1)
                # Dọn sạch hashtag khỏi tên cho gọn
                ten_khoan_chi = ten_khoan_chi.replace(hashtag, '').replace(hashtag.lower(), '').strip()
            
            # 4. Dọn dẹp nốt dấu gạch chéo, dấu phẩy, hai chấm hoặc khoảng trắng thừa ở 2 đầu
            ten_khoan_chi = re.sub(r'^[\/\-\s,:]+|[\/\-\s,:]+$', '', ten_khoan_chi)
            ten_khoan_chi = re.sub(r'\s+', ' ', ten_khoan_chi) # Ép khoảng trắng

            if not ten_khoan_chi:
                bot.reply_to(message, "⚠️ Thiếu tên khoản chi tiêu rồi sếp.")
                return

            # --- KIỂM TRA TRÙNG LẶP (CHỈ CHECK TÊN & CÙNG THÁNG) ---
            all_rows = sheet_budget.get_all_values()
            duplicate_row_index = -1
            old_tien = 0
            
            for i, row in enumerate(all_rows):
                if len(row) >= 4:
                    sheet_ky = row[1].strip() # Cột B: Kỳ lương
                    sheet_ten = row[2].strip().lower() # Cột C: Tên khoản chi
                        
                    # CHỈ CHECK: Phải cùng kỳ lương VÀ Cùng tên khoản chi
                    if sheet_ky == target_ky_luong and sheet_ten == ten_khoan_chi.lower():
                        duplicate_row_index = i + 1 # Gspread tính từ dòng 1
                        try: old_tien = int(re.sub(r'[^\d]', '', str(row[3])))
                        except: old_tien = 0
                        break

            if duplicate_row_index != -1:
                # Nếu trùng Tên & Tháng, lưu tạm và hiện 3 nút
                pending_add[message.chat.id] = {
                    "ky": target_ky_luong, "ten": ten_khoan_chi, "tien": money_val, 
                    "row": duplicate_row_index, "m_val": m_val, "y": y
                }
                
                markup = types.InlineKeyboardMarkup(row_width=2)
                btn_overwrite = types.InlineKeyboardButton("📝 Ghi đè số tiền", callback_data="force_overwrite")
                btn_new = types.InlineKeyboardButton("➕ Tạo khoản mới", callback_data="force_new")
                btn_cancel = types.InlineKeyboardButton("❌ Huỷ lệnh thêm", callback_data="force_cancel")
                markup.add(btn_overwrite, btn_new, btn_cancel)
                
                bot.reply_to(message, f"⚠️ Khoản **{ten_khoan_chi}** đã tồn tại trong **{target_ky_luong}** với số tiền `{format_vnd(old_tien)} đ`.\n\nSếp muốn ghi đè bằng số tiền mới (`{format_vnd(money_val)} đ`), tạo khoản mới, hay huỷ thao tác?", parse_mode='Markdown', reply_markup=markup)
                return
            else:
                # --- NẾU KHÔNG TRÙNG -> TẠO MÃ ID VÀ GHI BÌNH THƯỜNG ---
                year_code = str(y)[-2:]
                stt = 1
                for row in all_rows[1:]:
                    if len(row) >= 2 and row[1] == target_ky_luong:
                        stt += 1
                
                m_id = f"{year_code}{m_val:02d}-{stt:02d}" 
                
                # UPDATE CHÈN THÊM BIẾN hashtag VÀO CỘT F
                sheet_budget.append_row([f"'{m_id}", target_ky_luong, ten_khoan_chi, money_val, "⏳ Chờ chi", hashtag], value_input_option='USER_ENTERED')
                sheet_budget.sort((1, 'asc'), range='A2:F1000') 
                
                bot.reply_to(message, f"✅ **ĐÃ GHI SỔ THU CHI THÀNH CÔNG!**\n📌 Mã ID: `{m_id}`\n📅 Kỳ chi tiêu: **{target_ky_luong}**\n📝 Khoản chi: **{ten_khoan_chi}**\n💵 Số tiền: `{format_vnd(money_val)} đ`", parse_mode='Markdown')
                return
                
        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi ghi sổ: {e}")

    # REGEX 2: SỬA CẢ TÊN VÀ SỐ TIỀN 
    if text.startswith('sửa') or text.startswith('sua'):
        id_match = re.search(r'(\d{4}-?\d{2})', text)
        if id_match:
            try:
                target_id = id_match.group(1)
                # Tự động chèn gạch ngang
                if '-' not in target_id: target_id = f"{target_id[:4]}-{target_id[4:]}"
                
                parts = re.split(r'(?i)thành|thanh', original_text, maxsplit=1)
                if len(parts) == 2:
                    new_content = parts[1].strip()
                    
                    # --- BÓC TÁCH HASHTAG KHI SỬA ---
                    hashtag = ""
                    hashtag_match = re.search(r'(#\w+)', new_content)
                    if hashtag_match:
                        hashtag = hashtag_match.group(1)
                        # Rút hashtag ra khỏi nội dung
                        new_content = new_content.replace(hashtag, '').strip()

                    money_words = new_content.split()[-1] if new_content else ""
                    new_money = parse_money(money_words)
                    
                    if new_money > 0:
                        new_name = new_content.rsplit(money_words, 1)[0].strip()
                    else:
                        new_name = new_content 
                    
                    if new_money == 0 and not new_name and not hashtag:
                        bot.reply_to(message, "⚠️ Sếp chưa nhập nội dung mới để sửa.")
                        return

                    all_rows = sheet_budget.get_all_values()
                    row_index = -1
                    for i, row in enumerate(all_rows):
                        if len(row) > 0 and row[0].replace("'", "") == target_id:
                            row_index = i + 1; break

                    if row_index == -1:
                        bot.reply_to(message, f"❓ Không tìm thấy mã khoản chi `{target_id}` để sửa.")
                    else:
                        if new_name:
                            sheet_budget.update_cell(row_index, 3, new_name) # Cột C (Tên)
                        if new_money > 0:
                            sheet_budget.update_cell(row_index, 4, new_money) # Cột D (Tiền)
                        if hashtag:
                            sheet_budget.update_cell(row_index, 6, hashtag) # Cột F (Hashtag)
                            
                        msg_reply = f"✏️ Đã cập nhật khoản `{target_id}`:\n"
                        if new_name: msg_reply += f"Tên: **{new_name}**\n"
                        if new_money > 0: msg_reply += f"Tiền: `{format_vnd(new_money)} đ`\n"
                        if hashtag: msg_reply += f"Tag: `{hashtag}`" # Bọc backtick chống lỗi Markdown
                        
                        bot.reply_to(message, msg_reply, parse_mode='Markdown')
                else:
                    bot.reply_to(message, "⚠️ Sai cú pháp sửa. VD: `sửa 2606-01 thành Mua PC #mua_pc 4tr5`")
                return
            except Exception as e:
                error_msg = str(e)
                # Bịt mõm cái lỗi HTML 502 dài thò lò của Google
                if "502" in error_msg or "<html" in error_msg.lower() or "Bad Gateway" in error_msg:
                    bot.reply_to(message, "❌ Google Sheets vừa bị quá tải nhẹ. Sếp đợi 3 giây rồi gõ lại lệnh nhé!")
                else:
                    bot.reply_to(message, f"❌ Lỗi sửa khoản chi: {e}")
                return

    # REGEX 3: GẠCH NỢ (PHIÊN BẢN CỰC KỲ NGHIÊM NGẶT)
    if text.startswith('xong') or text.startswith('đã chi') or text.startswith('da chi'):
        # 1. Tìm Mã ID trước (Dạng 2606-03 hoặc 260603)
        id_match = re.search(r'(\d{4}-?\d{2}|\d{6})', text)
        if not id_match:
            bot.reply_to(message, "⚠️ Sếp chưa nhập đúng Mã ID. VD: `đã chi 2606-03`")
            return
            
        target_id_raw = id_match.group(1)
        target_id = f"{target_id_raw[:4]}-{target_id_raw[4:]}" if '-' not in target_id_raw else target_id_raw
        
        try:
            # 2. Bóc tách số tiền ra khỏi phần còn lại của câu
            # Xoá lệnh "xong/đã chi" và "mã ID" ra khỏi câu, chỉ để lại phần tiền
            text_without_cmd = text.replace(id_match.group(0), '').replace('xong', '').replace('đã chi', '').replace('da chi', '').strip()
            thuc_chi = parse_money(text_without_cmd) if text_without_cmd else 0

            all_rows = sheet_budget.get_all_values()
            row_index = -1
            for i, row in enumerate(all_rows):
                if len(row) > 0 and row[0].replace("'", "") == target_id:
                    row_index = i + 1; break

            if row_index == -1:
                bot.reply_to(message, f"❓ Không tìm thấy mã khoản chi `{target_id}`.")
            else:
                ten_cu = all_rows[row_index-1][2]
                try: tien_cu = int(re.sub(r'[^\d]', '', str(all_rows[row_index-1][3])))
                except: tien_cu = 0

                # 3. Xử lý logic gạch nợ
                if thuc_chi > 0 and thuc_chi != tien_cu:
                    ten_moi = f"{ten_cu} (Dự kiến: {format_vnd(tien_cu)}đ)"
                    sheet_budget.update_cell(row_index, 3, ten_moi)
                    sheet_budget.update_cell(row_index, 4, thuc_chi)
                    sheet_budget.update_cell(row_index, 5, "✅ Đã xong")
                    
                    chenh_lech = tien_cu - thuc_chi
                    msg = f"✅ Khoản `{target_id}` đã thanh toán!\n💸 Thực chi: `{format_vnd(thuc_chi)} đ`"
                    msg += f"\n🎉 Tiết kiệm: `{format_vnd(chenh_lech)} đ`" if chenh_lech > 0 else f"\n⚠️ Vượt: `{format_vnd(abs(chenh_lech))} đ`"
                    bot.reply_to(message, msg, parse_mode='Markdown')
                else:
                    sheet_budget.update_cell(row_index, 5, "✅ Đã xong") 
                    bot.reply_to(message, f"✅ Khoản `{target_id}` (**{ten_cu}**) đã đánh dấu: **Đã xong**!", parse_mode='Markdown')
            return
        except Exception as e:
            bot.reply_to(message, f"❌ Lỗi gạch nợ: {e}")
            return

    # --- LOGIC CHẤM CÔNG CŨ ---
    try:
        is_off_work = False
        type_day = ""
        ghi_chu = ""
        has_note = False
        
        if ':' in original_text and any(x in text for x in ['nghỉ', 'nghi']):
            parts = original_text.split(':', 1)
            ghi_chu = parts[1].strip()
            has_note = True if ghi_chu else False
            text = parts[0].strip().lower() 

        if 'nghỉ phép' in text or 'nghi phep' in text:
            is_off_work = True
            if 'phép năm' in text or 'phep nam' in text:
                type_day = "Nghỉ phép năm"
            else:
                type_day = "Nghỉ phép thường"
        elif 'nghỉ lễ' in text or 'nghi le' in text:
            is_off_work = True
            type_day = "Nghỉ lễ"
                
        if not has_note:
            note_match = re.search(r'(?i)note:\s*(.*)', original_text)
            if note_match:
                has_note = True
                ghi_chu = note_match.group(1).strip()
                text = text[:note_match.start()].strip() 

        matches = re.findall(r'(\d{1,2}[h:]\d{0,2})\s*([^\s\d]+)', text)
        gio_di, gio_ve = "", ""
        for time_str, keyword in matches:
            t_part = re.split(r'[h:]', time_str)
            h = t_part[0].zfill(2)
            m = t_part[1].zfill(2) if (len(t_part) > 1 and t_part[1]) else "00"
            formatted_time = f"{h}:{m}"
            
            if any(x in keyword for x in ['đi', 'di', 'đến', 'den', 'đê']):
                gio_di = formatted_time
            elif any(x in keyword for x in ['về', 've', 'tan', 'vê']):
                gio_ve = formatted_time

        if not gio_di and not gio_ve and not is_off_work:
            time_matches = re.findall(r'(\d{1,2})[h:](\d{0,2})', text)
            times = [f"{t[0].zfill(2)}:{t[1].zfill(2) if t[1] else '00'}" for t in time_matches]
            if times:
                gio_di = times[0]
                if len(times) >= 2: gio_ve = times[1]
            elif not has_note: 
                bot.reply_to(message, "⚠️ Nhắn thiếu thông tin rồi Hoàn ơi! (VD: `8h đi`, `note: đổi lịch` hoặc `xin nghỉ...`)")
                return

        now = datetime.now()
        date_match = re.search(r'(\d{1,2}/\d{1,2})', text)
        if date_match:
            d_p, m_p = date_match.group(1).split('/')
            target_date = f"{int(d_p)}/{int(m_p)}"
            dt_obj = datetime.strptime(f"{target_date}/{now.year}", "%d/%m/%Y")
        else:
            target_date = f"{now.day}/{now.month}"
            dt_obj = now
        
        if not type_day:
            is_holiday_work = any(x in text for x in ['ngày lễ', 'ngay le', 'lễ', 'le'])
            type_day = "Ngày lễ" if is_holiday_work else ("Chủ nhật" if dt_obj.weekday() == 6 else "Ngày thường")

        all_rows = sheet_data.get_all_values()
        row_index = -1
        search_alt = dt_obj.strftime("%d/%m/%Y")
        old_type = ""
        for i, row in enumerate(all_rows):
            d = row[0] if len(row) > 0 else ""
            if target_date == d or search_alt in d or d.startswith(target_date + "/"):
                row_index = i + 1
                old_type = row[1] if len(row) > 1 else ""
                break

        msg_ghi_chu = ""
        is_clearing_note = has_note and ghi_chu.lower() in ['xoá', 'xóa', 'clear', 'trống']
        if is_clearing_note:
            msg_ghi_chu = "\n🗑️ Đã làm sạch Ghi chú!"
        elif has_note and ghi_chu:
            msg_ghi_chu = f"\n📝 Note: {ghi_chu}"

        if row_index == -1: 
            if not gio_di and not gio_ve and not is_off_work:
                bot.reply_to(message, f"⚠️ Ngày {target_date} chưa có dữ liệu giờ giấc. Hãy nhập giờ đi/về trước khi gắn Ghi chú nhé!")
                return
                
            gio_di_val = "" if is_off_work else gio_di
            gio_ve_val = "" if is_off_work else gio_ve
            row_data = [target_date, type_day, gio_di_val, gio_ve_val]
            res = sheet_data.append_row(row_data, value_input_option='USER_ENTERED')
            
            if has_note and not is_clearing_note:
                try:
                    updated_range = res.get('updates', {}).get('updatedRange', '')
                    new_row = int(re.search(r'[A-Z](\d+)', updated_range).group(1))
                    sheet_data.update_cell(new_row, 9, ghi_chu) 
                except: pass
            
            if is_off_work:
                msg = f"✅ Đã ghi nhận ngày {target_date} là: **{type_day}**{msg_ghi_chu}"
            else:
                msg = f"✅ Tạo ngày {target_date} ({type_day}):\n🎬 Đi: {gio_di if gio_di else '--'} | 🏁 Về: {gio_ve if gio_ve else '--'}{msg_ghi_chu}"
        
        else: 
            if is_off_work:
                sheet_data.update_cell(row_index, 2, type_day)
                sheet_data.update_cell(row_index, 3, "") 
                sheet_data.update_cell(row_index, 4, "") 
                msg = f"🔄 Đã cập nhật ngày {target_date} thành: **{type_day}**{msg_ghi_chu}"
            else:
                if gio_di: sheet_data.update_cell(row_index, 3, gio_di)
                if gio_ve: sheet_data.update_cell(row_index, 4, gio_ve)
                if gio_di or gio_ve or (type_day == "Ngày lễ"): sheet_data.update_cell(row_index, 2, type_day)
                
                if not gio_di and not gio_ve:
                    msg = f"🔄 Đã cập nhật Ghi chú ngày {target_date}:{msg_ghi_chu}"
                else:
                    msg = f"🔄 Cập nhật ngày {target_date} ({type_day}):\n🎬 Đi: {gio_di if gio_di else 'Giữ nguyên'} | 🏁 Về: {gio_ve if gio_ve else 'Giữ nguyên'}{msg_ghi_chu}"

            if has_note:
                if is_clearing_note:
                    sheet_data.update_cell(row_index, 9, "") 
                else:
                    sheet_data.update_cell(row_index, 9, ghi_chu) 
            else:
                if not is_off_work and "nghỉ" in old_type.lower() and type_day in ["Ngày thường", "Chủ nhật", "Ngày lễ"]:
                    sheet_data.update_cell(row_index, 9, "")
                    msg += "\n🧹 Đã tự động xoá lý do nghỉ cũ."

        sheet_data.sort((1, 'asc'), range='A3:I1000')
        bot.reply_to(message, msg + "\n✨ Đã đồng bộ!", parse_mode='Markdown')

    except Exception as e:
        error_msg = str(e)
        if "104" in error_msg or "Connection reset" in error_msg:
            bot.reply_to(message, "⚠️ Google Sheets vừa 'dập máy' đột ngột. Ông nhắn lại câu vừa rồi giúp tôi nhé!")
        else:
            bot.reply_to(message, f"❌ Lỗi: {e}")

# --- XỬ LÝ NÚT BẤM KHI TRÙNG LẶP KHOẢN CHI ---
@bot.callback_query_handler(func=lambda call: call.data in ["force_overwrite", "force_new", "force_cancel"])
def handle_duplicate_add(call):
    chat_id = call.message.chat.id
    if chat_id not in pending_add:
        bot.answer_callback_query(call.id, "❌ Yêu cầu đã cũ hoặc đã được xử lý!")
        return
        
    data = pending_add[chat_id]
    ky = data["ky"]
    ten = data["ten"]
    tien = data["tien"]
    row_index = data["row"]
    m_val = data["m_val"]
    y = data["y"]
    
    bot.answer_callback_query(call.id)
    
    try:
        if call.data == "force_cancel":
            # HUỶ LỆNH: Xoá nút và báo ngay lập tức (không cần loading vì phản hồi tức thì)
            bot.edit_message_text(f"❌ **Đã huỷ thao tác!**\nSếp đã huỷ việc thêm khoản chi **{ten}** vào {ky}.", chat_id, call.message.message_id, parse_mode='Markdown')
            
        elif call.data == "force_overwrite":
            # 1. HIỆN LOADING STATE
            bot.edit_message_text(f"⏳ Dạ sếp! Đợi em xíu để em xoá số cũ và ghi đè số tiền mới cho khoản **{ten}** nhé...", chat_id, call.message.message_id, parse_mode='Markdown')
            
            # 2. XỬ LÝ DỮ LIỆU
            sheet_budget.update_cell(row_index, 4, tien) 
            sheet_budget.update_cell(row_index, 5, "⏳ Chờ chi") 
            
            # 3. TRẢ KẾT QUẢ CUỐI CÙNG
            bot.edit_message_text(f"📝 **Đã ghi đè thành công!**\nKhoản: **{ten}** ({ky}) đã được cập nhật thành mức tiền mới: `{format_vnd(tien)} đ` và đặt lại trạng thái Chờ chi.", chat_id, call.message.message_id, parse_mode='Markdown')
            
        elif call.data == "force_new":
            # 1. HIỆN LOADING STATE
            bot.edit_message_text(f"⏳ Dạ sếp! Đợi em vài giây để em chèn thêm một khoản **{ten}** mới tinh vào sổ nhé...", chat_id, call.message.message_id, parse_mode='Markdown')
            
            # 2. XỬ LÝ DỮ LIỆU
            all_rows = sheet_budget.get_all_values()
            year_code = str(y)[-2:]
            stt = 1
            for row in all_rows[1:]:
                if len(row) >= 2 and row[1] == ky:
                    stt += 1
            
            m_id = f"{year_code}{m_val:02d}-{stt:02d}" 
            sheet_budget.append_row([f"'{m_id}", ky, ten, tien, "⏳ Chờ chi"], value_input_option='USER_ENTERED')
            sheet_budget.sort((1, 'asc'), range='A2:F1000')
            
            # 3. TRẢ KẾT QUẢ CUỐI CÙNG
            bot.edit_message_text(f"➕ **Đã tạo thêm một khoản chi mới độc lập!**\n📌 Mã ID: `{m_id}`\n📅 Kỳ chi tiêu: **{ky}**\n📝 Khoản chi: **{ten}**\n💵 Số tiền: `{format_vnd(tien)} đ`", chat_id, call.message.message_id, parse_mode='Markdown')
        
        # Dọn rác bộ nhớ sau khi bấm nút (Cực kỳ quan trọng để bot không bị loạn)
        del pending_add[chat_id]
        
    except Exception as e:
        bot.edit_message_text(f"❌ Lỗi cập nhật bảng: {e}", chat_id, call.message.message_id)

# --- XỬ LÝ WIZARD NÚT BẤM XOÁ KHOẢN CHI (CÓ PHÂN TRANG) ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('delmonth_') or call.data.startswith('delitem_') or call.data.startswith('delpage_') or call.data == 'delcancel')
def handle_inline_delete(call):
    bot.answer_callback_query(call.id)
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    
    if call.data == 'delcancel':
        bot.edit_message_text("❌ **Đã huỷ thao tác xoá!**", chat_id, msg_id, parse_mode='Markdown')
        return
        
    if call.data.startswith('delpage_'):
        page = int(call.data.split('_')[1])
        try:
            all_rows = sheet_budget.get_all_values()
            months = []
            for row in all_rows[1:]:
                if len(row) >= 2 and row[1].startswith("Tháng") and row[1] not in months:
                    months.append(row[1])
                    
            def sort_key(m_str):
                try:
                    m, y = map(int, m_str.replace("Tháng ", "").split('/'))
                    return y, m
                except: return 0, 0
            months.sort(key=sort_key)
            
            markup = get_months_keyboard(months, page, prefix="del")
            bot.edit_message_text("Sếp muốn xoá khoản chi của **kỳ lương nào**?\n*(Hoặc gõ trực tiếp `Xoá [Mã ID]` nếu khoản ở trang quá xa)*", chat_id, msg_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi chuyển trang: {e}", chat_id, msg_id)
        return

    if call.data.startswith('delmonth_'):
        month_val = call.data.split('_')[1] 
        target_ky_luong = f"Tháng {month_val}"
        
        bot.edit_message_text(f"⏳ Đang tải danh sách các khoản chi của **{target_ky_luong}**...", chat_id, msg_id, parse_mode='Markdown')
        
        try:
            all_rows = sheet_budget.get_all_values()
            items = []
            for row in all_rows[1:]:
                if len(row) >= 4 and row[1] == target_ky_luong:
                    m_id = row[0].replace("'", "")
                    items.append({"id": m_id, "name": row[2], "money": row[3]})
                    
            if not items:
                bot.edit_message_text(f"Kỳ lương **{target_ky_luong}** không có khoản nào để xoá sếp ạ!", chat_id, msg_id, parse_mode='Markdown')
                return
                
            markup = types.InlineKeyboardMarkup(row_width=1)
            for item in items:
                btn_text = f"[{item['id']}] {item['name']} - {item['money']}"
                markup.add(types.InlineKeyboardButton(btn_text, callback_data=f"delitem_{item['id']}"))
                
            markup.add(types.InlineKeyboardButton("❌ Huỷ thao tác", callback_data="delcancel"))
            bot.edit_message_text(f"Sếp muốn xoá khoản nào trong **{target_ky_luong}**?\n*(Cẩn thận ấn nhầm nhé!)*", chat_id, msg_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi tải dữ liệu: {e}", chat_id, msg_id)
            
    elif call.data.startswith('delitem_'):
        target_id = call.data.split('_')[1]
        bot.edit_message_text(f"⏳ Dạ sếp! Đợi em rút khoản `{target_id}` ra khỏi sổ và dọn dẹp lại nhé...", chat_id, msg_id, parse_mode='Markdown')
        
        try:
            all_rows = sheet_budget.get_all_values()
            row_index = -1
            target_ky_luong = ""
            ten_khoan = ""
            
            for i, row in enumerate(all_rows):
                if len(row) > 0 and row[0].replace("'", "") == target_id:
                    row_index = i + 1
                    target_ky_luong = row[1]
                    ten_khoan = row[2]
                    break
                    
            if row_index == -1:
                bot.edit_message_text(f"❓ Không tìm thấy mã `{target_id}`. Có thể sếp đã xoá nó từ trước rồi!", chat_id, msg_id, parse_mode='Markdown')
            else:
                sheet_budget.delete_rows(row_index)
                reindex_budget_sheet(target_ky_luong)
                sheet_budget.sort((1, 'asc'), range='A2:F1000')
                bot.edit_message_text(f"🗑️ Đã xoá khoản chi **{ten_khoan}** `{target_id}`.\n✨ Số thứ tự các mã ID còn lại đã được cuốn chiếu gọn gàng!", chat_id, msg_id, parse_mode='Markdown')
        except Exception as e:
            bot.edit_message_text(f"❌ Lỗi khi xoá: {e}", chat_id, msg_id)

# --- 5. KÍCH HOẠT SONG SONG ---
if __name__ == "__main__":
    t = Thread(target=run)
    t.daemon = True
    t.start()
    
    print("Bot Johnny đang chạy trên Render...")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)