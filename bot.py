import logging
import sqlite3
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

# إعداد السجلات (Logging)
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# إعداد قاعدة البيانات
def init_db():
    conn = sqlite3.connect('med_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            semester INTEGER
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS lectures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER,
            title TEXT NOT NULL,
            file_id TEXT,
            FOREIGN KEY (subject_id) REFERENCES subjects (id)
        )
    ''')
    conn.commit()
    conn.close()

# الحصول على معرفات المشرفين من البيئة
def get_admin_ids():
    admin_ids_str = os.getenv("ADMIN_IDS", "")
    return [int(id.strip()) for id in admin_ids_str.split(",") if id.strip().isdigit()]

# دالة البداية /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [InlineKeyboardButton("الفصل الأول", callback_query_data='sem_1')],
        [InlineKeyboardButton("الفصل الثاني", callback_query_data='sem_2')]
    ]
    if update.effective_user.id in get_admin_ids():
        keyboard.append([InlineKeyboardButton("⚙️ لوحة الإدارة", callback_query_data='admin_panel')])
        
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text('أهلاً بك في بوت محاضرات السنة الثانية طب بشري. اختر الفصل الدراسي:', reply_markup=reply_markup)

# عرض المواد (المجلدات)
async def show_subjects(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    semester = int(query.data.split('_')[1])
    
    conn = sqlite3.connect('med_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT id, name FROM subjects WHERE semester = ?', (semester,))
    subjects = cursor.fetchall()
    conn.close()

    keyboard = [[InlineKeyboardButton(name, callback_query_data=f'sub_{id}')] for id, name in subjects]
    keyboard.append([InlineKeyboardButton("العودة", callback_query_data='back_to_start')])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(text=f"مواد الفصل {semester}:", reply_markup=reply_markup)

# عرض المحاضرات وإرسالها
async def show_lectures(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    subject_id = int(query.data.split('_')[1])
    
    conn = sqlite3.connect('med_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT name, semester FROM subjects WHERE id = ?', (subject_id,))
    subject_info = cursor.fetchone()
    if not subject_info:
        await query.edit_message_text("عذراً، هذه المادة لم تعد موجودة.")
        return
    
    subject_name, semester = subject_info
    cursor.execute('SELECT title, file_id FROM lectures WHERE subject_id = ?', (subject_id,))
    lectures = cursor.fetchall()
    conn.close()

    if not lectures:
        await query.edit_message_text(f"لا توجد محاضرات حالياً لمادة {subject_name}.", 
                                     reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة", callback_query_data=f'sem_{semester}')]]))
    else:
        await query.message.reply_text(f"محاضرات مادة {subject_name}:")
        for title, file_id in lectures:
            await query.message.reply_document(document=file_id, caption=title)
        await query.message.reply_text("اختر مادة أخرى أو عد للقائمة:", 
                                       reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة", callback_query_data=f'sem_{semester}')]]))

# لوحة الإدارة
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query.from_user.id not in get_admin_ids():
        await query.answer("عذراً، هذا القسم للمشرفين فقط.", show_alert=True)
        return
    
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("➕ إضافة مادة (مجلد)", callback_query_data='admin_add_sub')],
        [InlineKeyboardButton("❌ حذف مادة (مجلد)", callback_query_data='admin_del_sub')],
        [InlineKeyboardButton("📄 إضافة محاضرة لملف", callback_query_data='admin_add_lec')],
        [InlineKeyboardButton("العودة للرئيسية", callback_query_data='back_to_start')]
    ]
    await query.edit_message_text("لوحة الإدارة - اختر ما تريد القيام به:", reply_markup=InlineKeyboardMarkup(keyboard))

# إضافة مادة (مجلد)
async def admin_add_sub_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("الفصل الأول", callback_query_data='add_sub_1')],
        [InlineKeyboardButton("الفصل الثاني", callback_query_data='add_sub_2')]
    ]
    await query.edit_message_text("اختر الفصل الدراسي للمادة الجديدة:", reply_markup=InlineKeyboardMarkup(keyboard))

async def admin_add_sub_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    semester = int(query.data.split('_')[2])
    context.user_data['adding_sub_sem'] = semester
    await query.edit_message_text(f"حسناً، أرسل الآن اسم المادة الجديدة للفصل {semester}:")

# حذف مادة (مجلد)
async def admin_del_sub_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    conn = sqlite3.connect('med_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT id, name FROM subjects')
    subjects = cursor.fetchall()
    conn.close()
    
    if not subjects:
        await query.edit_message_text("لا توجد مواد لحذفها.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة", callback_query_data='admin_panel')]]))
        return

    keyboard = [[InlineKeyboardButton(f"حذف: {name}", callback_query_data=f'del_sub_id_{id}')] for id, name in subjects]
    keyboard.append([InlineKeyboardButton("إلغاء", callback_query_data='admin_panel')])
    await query.edit_message_text("اختر المادة التي تريد حذفها (سيتم حذف محاضراتها أيضاً!):", reply_markup=InlineKeyboardMarkup(keyboard))

async def admin_del_sub_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    sub_id = int(query.data.split('_')[3])
    
    conn = sqlite3.connect('med_bot.db')
    cursor = conn.cursor()
    cursor.execute('DELETE FROM lectures WHERE subject_id = ?', (sub_id,))
    cursor.execute('DELETE FROM subjects WHERE id = ?', (sub_id,))
    conn.commit()
    conn.close()
    
    await query.edit_message_text("✅ تم حذف المادة وجميع محاضراتها بنجاح.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة", callback_query_data='admin_panel')]]))

# إضافة محاضرة
async def admin_add_lec_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    conn = sqlite3.connect('med_bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT id, name FROM subjects')
    subjects = cursor.fetchall()
    conn.close()
    
    if not subjects:
        await query.edit_message_text("يجب إضافة مادة أولاً قبل إضافة المحاضرات.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة", callback_query_data='admin_panel')]]))
        return

    keyboard = [[InlineKeyboardButton(name, callback_query_data=f'add_lec_to_{id}')] for id, name in subjects]
    keyboard.append([InlineKeyboardButton("إلغاء", callback_query_data='admin_panel')])
    await query.edit_message_text("اختر المادة التي تريد إضافة محاضرة إليها:", reply_markup=InlineKeyboardMarkup(keyboard))

async def admin_add_lec_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    sub_id = int(query.data.split('_')[3])
    context.user_data['waiting_for_file_sub'] = sub_id
    await query.edit_message_text("حسناً، قم الآن بإرسال ملف المحاضرة (PDF أو غيره) وسأقوم بحفظه.")

# معالجة الرسائل النصية والملفات
async def handle_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id not in get_admin_ids():
        return

    # إضافة مادة جديدة
    if 'adding_sub_sem' in context.user_data:
        semester = context.user_data.pop('adding_sub_sem')
        name = update.message.text
        conn = sqlite3.connect('med_bot.db')
        cursor = conn.cursor()
        cursor.execute('INSERT INTO subjects (name, semester) VALUES (?, ?)', (name, semester))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ تم إضافة مادة '{name}' للفصل {semester} بنجاح.", 
                                        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة للوحة الإدارة", callback_query_data='admin_panel')]]))
        return

    # إضافة ملف محاضرة
    if 'waiting_for_file_sub' in context.user_data and update.message.document:
        sub_id = context.user_data.pop('waiting_for_file_sub')
        file_id = update.message.document.file_id
        file_name = update.message.document.file_name or "محاضرة"
        conn = sqlite3.connect('med_bot.db')
        cursor = conn.cursor()
        cursor.execute('INSERT INTO lectures (subject_id, title, file_id) VALUES (?, ?, ?)', (sub_id, file_name, file_id))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ تم حفظ المحاضرة '{file_name}' بنجاح.", 
                                        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("العودة للوحة الإدارة", callback_query_data='admin_panel')]]))
        return

# العودة للبداية
async def back_to_start_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton("الفصل الأول", callback_query_data='sem_1')], [InlineKeyboardButton("الفصل الثاني", callback_query_data='sem_2')]]
    if query.from_user.id in get_admin_ids():
        keyboard.append([InlineKeyboardButton("⚙️ لوحة الإدارة", callback_query_data='admin_panel')])
    await query.edit_message_text('اختر الفصل الدراسي:', reply_markup=InlineKeyboardMarkup(keyboard))

def main():
    init_db()
    token = os.getenv("TELEGRAM_TOKEN")
    if not token:
        print("Error: TELEGRAM_TOKEN not found!")
        return
    
    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(back_to_start_callback, pattern='^back_to_start$'))
    application.add_handler(CallbackQueryHandler(show_subjects, pattern='^sem_'))
    application.add_handler(CallbackQueryHandler(show_lectures, pattern='^sub_'))
    application.add_handler(CallbackQueryHandler(admin_panel, pattern='^admin_panel$'))
    application.add_handler(CallbackQueryHandler(admin_add_sub_start, pattern='^admin_add_sub$'))
    application.add_handler(CallbackQueryHandler(admin_add_sub_name, pattern='^add_sub_'))
    application.add_handler(CallbackQueryHandler(admin_del_sub_list, pattern='^admin_del_sub$'))
    application.add_handler(CallbackQueryHandler(admin_del_sub_confirm, pattern='^del_sub_id_'))
    application.add_handler(CallbackQueryHandler(admin_add_lec_list, pattern='^admin_add_lec$'))
    application.add_handler(CallbackQueryHandler(admin_add_lec_file, pattern='^add_lec_to_'))
    application.add_handler(MessageHandler(filters.TEXT | filters.Document.ALL, handle_messages))
    application.run_polling()

if __name__ == '__main__':
    main()
