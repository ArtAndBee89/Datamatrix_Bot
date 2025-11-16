import asyncio
from concurrent.futures import ThreadPoolExecutor
from aiogram import Bot, Dispatcher, types, executor
from aiogram.types import InputFile, ReplyKeyboardMarkup, KeyboardButton
from pylibdmtx.pylibdmtx import decode
from PIL import Image
import io
import fitz  # PyMuPDF

bot = Bot(token='токен для бота')
dp = Dispatcher(bot)

user_files = {}

menu_kb = ReplyKeyboardMarkup(resize_keyboard=True)
menu_kb.add(KeyboardButton('/start'), KeyboardButton('/help'))

# Создаём глобальный пул потоков
executor_pool = ThreadPoolExecutor(max_workers=4)  # Можно настроить количество потоков

async def run_blocking_io(func, *args):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(executor_pool, func, *args)

def decode_datamatrix_from_bytes(file_bytes):
    img = Image.open(io.BytesIO(file_bytes))
    decoded = decode(img)
    if decoded:
        return "; ".join(d.data.decode() for d in decoded)
    else:
        return None

@dp.message_handler(commands=['start'])
async def start_handler(message: types.Message):
    user_files[message.from_user.id] = []
    await message.reply(
        "Привет! Отправь мне изображения или PDF с DataMatrix, затем /done",
        reply_markup=menu_kb
    )

@dp.message_handler(commands=['help'])
async def help_handler(message: types.Message):
    help_text = (
        "Я бот для распознавания DataMatrix на изображениях и PDF.\n\n"
        "Команды:\n"
        "/start - начать работу\n"
        "/help - показать это сообщение\n"
        "/done - обработать полученные файлы и получить результаты\n\n"
        "Отправь изображения или PDF-файлы с DataMatrix, а затем команду /done."
    )
    await message.reply(help_text, reply_markup=menu_kb)

@dp.message_handler(content_types=types.ContentType.PHOTO)
async def photo_handler(message: types.Message):
    photo = message.photo[-1]
    file = await photo.get_file()
    file_bytes = io.BytesIO()
    await file.download(destination=file_bytes)
    file_bytes.seek(0)
    user_files.setdefault(message.from_user.id, []).append(file_bytes.read())
    await message.reply("Фото получено, отправь ещё или /done", reply_markup=menu_kb)

@dp.message_handler(content_types=types.ContentType.DOCUMENT)
async def pdf_handler(message: types.Message):
    document = message.document
    if not document.file_name.lower().endswith('.pdf'):
        await message.reply("Пожалуйста, отправьте PDF-файл.", reply_markup=menu_kb)
        return

    file_bytes = io.BytesIO()
    await document.download(destination=file_bytes)
    file_bytes.seek(0)

    try:
        doc = fitz.open(stream=file_bytes.read(), filetype="pdf")
    except Exception as e:
        await message.reply(f"Ошибка при открытии PDF: {e}", reply_markup=menu_kb)
        return

    user_files.setdefault(message.from_user.id, [])
    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        pix = page.get_pixmap()
        img_bytes = pix.tobytes(output="png")
        user_files[message.from_user.id].append(img_bytes)

    await message.reply(f"PDF обработан: {len(doc)} страниц(ы) добавлено. Теперь отправьте ещё файлы или /done.",
                        reply_markup=menu_kb)

@dp.message_handler(commands=['done'])
async def done_handler(message: types.Message):
    files = user_files.get(message.from_user.id, [])
    if not files:
        await message.reply("Нет полученных изображений.", reply_markup=menu_kb)
        return
    await message.reply("Обработка началась.", reply_markup=menu_kb)


    results = []
    # Обрабатываем каждый файл в пуле потоков, не блокируя event loop
    #tasks = [run_blocking_io(decode_datamatrix_from_bytes, file_bytes) for file_bytes in files]
    #results = await asyncio.gather(*tasks)

    for i, file_bytes in enumerate(files, 1):
        text = await run_blocking_io(decode_datamatrix_from_bytes, file_bytes)
        if text:
            results.append(f"{text}")
        else:
            results.append(f"Файл {i}: DataMatrix не найден")


    result_text = "\n".join(results)
    result_file = io.BytesIO(result_text.encode('utf-8'))
    result_file.name = "results.txt"
    await message.reply_document(document=InputFile(result_file), reply_markup=menu_kb)
    await message.reply("Обработка завершена!", reply_markup=menu_kb)
    user_files[message.from_user.id] = []

if __name__ == '__main__':
    executor.start_polling(dp)