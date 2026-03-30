from dotenv import load_dotenv
import telebot
import google.generativeai as genai
from PIL import Image
import io
import json
import os
import re
from telebot.types import ReplyKeyboardMarkup, KeyboardButton

# ============== CONFIG ==============
# ============== CONFIG ==============
# ============== CONFIG ==============
load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
    raise ValueError("❌ Missing TELEGRAM_TOKEN or GEMINI_API_KEY in .env file")

JSON_FILE = 'user_locations.json'
TG_LIMIT = 4000
bot = telebot.TeleBot(TELEGRAM_TOKEN, parse_mode='HTML')
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

# ============== JSON HANDLING ==============
def load_user_data():
    if os.path.exists(JSON_FILE):
        with open(JSON_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_user_data(data):
    with open(JSON_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def get_user_location(user_id):
    data = load_user_data()
    return data.get(str(user_id))

def save_user_location(user_id, latitude, longitude):
    data = load_user_data()
    data[str(user_id)] = {
        'latitude': latitude,
        'longitude': longitude
    }
    save_user_data(data)

# ============== HTML CLEANER ==============
def clean_html_tags(text):
    """Convert markdown-style formatting to HTML and ensure tags are properly closed"""
    # Convert **bold** to <b>bold</b>
    text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
    # Convert *italic* to <i>italic</i> 
    text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
    # Convert __underline__ to <u>underline</u>
    text = re.sub(r'__(.*?)__', r'<u>\1</u>', text)
    # Convert `code` to <code>code</code>
    text = re.sub(r'`(.*?)`', r'<code>\1</code>', text)
    
    # Fix any unclosed tags (simple check for common issues)
    tags_to_check = ['b', 'i', 'u', 'code']
    for tag in tags_to_check:
        open_count = text.count(f'<{tag}>')
        close_count = text.count(f'</{tag}>')
        if open_count > close_count:
            text += f'</{tag}>' * (open_count - close_count)
    
    return text

# ============== SMART TEXT SPLITTER ==============
def smart_split_text(text, limit=TG_LIMIT):
    """Split text at paragraph boundaries when possible"""
    if len(text) <= limit:
        return [text]
    
    parts = []
    remaining = text
    
    while len(remaining) > limit:
        # Try to find a paragraph break within the limit
        split_point = -1
        
        # Look for paragraph breaks (double newline)
        paragraph_break = remaining.rfind('\n\n', 0, limit)
        if paragraph_break > limit * 0.7:  # Only use if it's reasonably far into the text
            split_point = paragraph_break + 2
        
        # If no good paragraph break, look for sentence endings
        if split_point == -1:
            sentence_endings = ['. ', '! ', '? ', ':\n', '.\n', '!\n', '?\n']
            for ending in sentence_endings:
                pos = remaining.rfind(ending, 0, limit)
                if pos > limit * 0.5:  # Only use if it's past halfway
                    split_point = pos + len(ending)
                    break
        
        # If still no good split point, look for line breaks
        if split_point == -1:
            line_break = remaining.rfind('\n', 0, limit)
            if line_break > limit * 0.3:
                split_point = line_break + 1
        
        # If all else fails, split at word boundary
        if split_point == -1:
            split_point = remaining.rfind(' ', 0, limit)
            if split_point > 0:
                split_point += 1
        
        # If we still couldn't find a split point, force split at limit
        if split_point == -1 or split_point == 0:
            split_point = limit
        
        # Add the part and continue
        parts.append(remaining[:split_point].strip())
        remaining = remaining[split_point:].strip()
    
    if remaining:
        parts.append(remaining)
    
    return parts

def send_long_message(chat_id, text, reply_to=None):
    # Clean HTML tags first
    cleaned_text = clean_html_tags(text)
    parts = smart_split_text(cleaned_text)
    
    for i, part in enumerate(parts):
        try:
            bot.send_message(
                chat_id,
                part,
                reply_to_message_id=reply_to if i == 0 else None,
                parse_mode='HTML'
            )
        except Exception as e:
            # If HTML parsing fails, send without formatting
            try:
                bot.send_message(
                    chat_id,
                    part,
                    reply_to_message_id=reply_to if i == 0 else None
                )
            except:
                pass

# ============== RECYCLING CENTERS ==============
RECYCLING_CENTERS = [
    {
        "name": "♻️ CERO Recycling Facility",
        "address": "B-10, Ecotech-1 Extension",
        "phone": "📞 1800-267-6000",
        "map_link": "https://maps.google.com/?q=B-10+Ecotech-1+Extension+Greater+Noida",
        "type": "Plastic, Paper, Metal"
    },
    {
        "name": "🟢 Green Dream Recyclers",
        "address": "Ecotech-3, Greater Noida",
        "phone": "📞 Contact for details",
        "map_link": "https://maps.google.com/?q=Ecotech-3+Greater+Noida",
        "type": "E-waste, Plastic"
    },
    {
        "name": "📦 NPCL Reverse Vending Machines",
        "address": "Knowledge Park, TechZone",
        "phone": "🤖 24/7 Available",
        "map_link": "https://maps.google.com/?q=Knowledge+Park+TechZone+Greater+Noida",
        "type": "Plastic Bottles, Cans"
    },
    {
        "name": "🏭 GNIDA Material Recovery Facility",
        "address": "Ecotech-12, Greater Noida",
        "phone": "📞 Contact GNIDA",
        "map_link": "https://maps.google.com/?q=Ecotech-12+Greater+Noida",
        "type": "Mixed Recyclables"
    }
]

def get_nearby_centers_text():
    text = "📍 <b>Nearby Recycling Centers</b>\n\n"
    for center in RECYCLING_CENTERS:
        text += f"<b>{center['name']}</b>\n"
        text += f"📍 {center['address']}\n"
        text += f"{center['phone']}\n"
        text += f"🔄 Accepts: {center['type']}\n"
        text += f"🗺️ <a href='{center['map_link']}'>View on Google Maps</a>\n\n"
    return text

# ============== LOCATION BUTTON ==============
def location_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    button = KeyboardButton("📍 Share Location", request_location=True)
    markup.add(button)
    return markup

# ============== MAIN MENU ==============
def main_menu_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("♻️ Recycle Now", "📍 My Location")
    markup.add("🏭 Recycling Centers", "❓ Help")
    markup.add("👑 Developer Info")
    return markup

# ============== START ==============
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    user_location = get_user_location(user_id)
    
    welcome_text = (
        "🌍 <b>Welcome to EcoRecycle Bot!</b>\n\n"
        "I help you identify recyclable items and find nearby recycling centers.\n\n"
        "📸 <b>Send me any photo</b> of waste/objects and I'll analyze:\n"
        "• Material type\n"
        "• Recyclability\n"
        "• How to recycle\n\n"
        "💬 <b>You can also chat with me</b> about recycling tips, waste management, or environmental queries!\n\n"
        "📍 <b>Please share your location</b> to find nearby recycling centers."
    )
    
    if user_location:
        bot.reply_to(message, welcome_text, reply_markup=main_menu_keyboard())
    else:
        bot.reply_to(message, welcome_text, reply_markup=location_keyboard())

# ============== LOCATION HANDLER ==============
@bot.message_handler(content_types=['location'])
def handle_location(message):
    user_id = message.from_user.id
    latitude = message.location.latitude
    longitude = message.location.longitude
    
    save_user_location(user_id, latitude, longitude)
    
    success_text = (
        "✅ <b>Location saved successfully!</b>\n\n"
        "📍 Your location has been recorded. Now I can help you find nearby recycling centers.\n\n"
        "What would you like to do?\n"
        "• 📸 Send a photo for analysis\n"
        "• 🏭 View recycling centers near you\n"
        "• 💬 Ask recycling questions"
    )
    
    bot.reply_to(message, success_text, reply_markup=main_menu_keyboard())

# ============== TEXT CHAT HANDLER ==============
@bot.message_handler(func=lambda message: True)
def handle_text(message):
    text = message.text.lower()
    user_id = message.from_user.id
    user_location = get_user_location(user_id)
    
    if text == "♻️ recycle now":
        bot.reply_to(message, 
                     "📸 <b>Send me a photo</b> of the item you want to recycle.\n\n"
                     "I'll analyze the material and tell you how to recycle it properly!")
        return
    
    elif text == "📍 my location":
        if user_location:
            location_text = (
                f"📍 <b>Your Saved Location</b>\n\n"
                f"Latitude: {user_location['latitude']}\n"
                f"Longitude: {user_location['longitude']}\n\n"
                f"🗺️ <a href='https://maps.google.com/?q={user_location['latitude']},{user_location['longitude']}'>View on Google Maps</a>"
            )
            bot.reply_to(message, location_text)
        else:
            bot.reply_to(message, 
                        "❌ <b>Location not found</b>\n\nPlease share your location using the button below.",
                        reply_markup=location_keyboard())
        return
    
    elif text == "🏭 recycling centers":
        nearby_text = get_nearby_centers_text()
        nearby_text += "\n💡 <i>Tip: Click on Google Maps links for directions!</i>"
        send_long_message(message.chat.id, nearby_text, reply_to=message.message_id)
        return
    
    elif text == "❓ help":
        help_text = (
            "❓ <b>How to use EcoRecycle Bot</b>\n\n"
            "📸 <b>Photo Analysis</b>\n"
            "• Send any waste/object photo\n"
            "• Get material & recycling info\n\n"
            "💬 <b>Chat Features</b>\n"
            "• Ask recycling questions\n"
            "• Get waste management tips\n"
            "• Environmental advice\n\n"
            "📍 <b>Location Features</b>\n"
            "• Share location for nearby centers\n"
            "• Get Google Maps directions\n\n"
            "♻️ <b>Commands</b>\n"
            "/start - Restart the bot\n"
            "Just type or send photos to chat!"
        )
        bot.reply_to(message, help_text)
        return
    elif text == "👑 developer info":
        dinfo_text = (
            "🧑‍💻<b> Name</b> : <code>Yash Pratap Shahi</code>\n\n"
            "🎓<b> Education</b> : <code>B.Tech in Computer Science</code>\n\n"
            "📧<b> Email</b> : <code>shahiyashpratap15@gmail.com</code>\n\n"
            "🤖<b> Code Info </b> : <code>Python 3.11 || Telegram API</code>\n\n"
        )
        bot.reply_to(message, dinfo_text)
        return
    
    else:
        # General chat with Gemini
        wait_msg = bot.reply_to(message, "🤔 <i>Thinking...</i>")
        
        try:
            # Enhanced prompt to request HTML formatting
            context = ""
            if user_location:
                context = f"(User is in Greater Noida area with coordinates: {user_location['latitude']}, {user_location['longitude']}. "
                context += "Consider local recycling facilities if relevant.)\n\n"
            
            prompt = context + message.text + "\n\nIMPORTANT FORMATTING INSTRUCTIONS:\n" + \
                     "- Use <b>bold</b> tags for important text, NOT asterisks\n" + \
                     "- Use <i>italic</i> tags for emphasis\n" + \
                     "- Use bullet points with • symbol\n" + \
                     "- Keep paragraphs short and well-structured\n" + \
                     "- Use emojis where appropriate\n" + \
                     "Provide helpful, accurate information about recycling, waste management, or environmental topics."
            
            response = model.generate_content(prompt)
            reply = response.text.strip()
            
            # Delete wait message
            try:
                bot.delete_message(message.chat.id, wait_msg.message_id)
            except:
                pass
            
            send_long_message(message.chat.id, reply, reply_to=message.message_id)
            
        except Exception as e:
            try:
                bot.delete_message(message.chat.id, wait_msg.message_id)
            except:
                pass
            bot.reply_to(message, f"❌ Error: {str(e)}")

# ============== PHOTO HANDLER ==============
@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    user_id = message.from_user.id
    user_location = get_user_location(user_id)
    wait_msg = None
    
    try:
        wait_msg = bot.reply_to(message, "🔍 <i>Analyzing your image...</i>")

        # download photo
        file_info = bot.get_file(message.photo[-1].file_id)
        downloaded_file = bot.download_file(file_info.file_path)
        pil_image = Image.open(io.BytesIO(downloaded_file))

        # Add location context to prompt if available
        location_context = ""
        if user_location:
            location_context = f"User is in Greater Noida area. Consider local recycling options.\n"
        
        prompt = (
            location_context +
            "Analyze this image and provide a detailed response with proper HTML formatting:\n\n"
            "📦 <b>OBJECT IDENTIFICATION</b>\n"
            "- Object name\n"
            "- Exact material type\n"
            "- Brand if visible\n"
            "- Estimated size\n"
            "- Positive use done by waste centers\n"
            "- Condition\n\n"
            "♻️ <b>RECYCLABILITY</b>\n"
            "- Is it recyclable? (Yes/No/Maybe)\n"
            "- Recycling method\n"
            "- Special instructions\n\n"
            "💡 <b>TIPS</b>\n"
            "- How to prepare for recycling\n"
            "- Environmental impact\n"
            "- Alternative uses if applicable\n\n"
            "IMPORTANT: Use <b>bold</b> tags, NOT asterisks. Use • for bullet points."
        )

        response = model.generate_content([prompt, pil_image])
        analysis = response.text.strip()

        # delete wait message
        try:
            bot.delete_message(message.chat.id, wait_msg.message_id)
        except:
            pass

        final_text = (
            "📸 <b>IMAGE ANALYSIS RESULT</b>\n\n"
            + analysis +
            "\n\n━━━━━━━━━━━━━━━━━━━━━━\n\n" +
            get_nearby_centers_text() +
            "\n💡 <i>For more help, just ask me any recycling questions!</i>"
        )

        send_long_message(
            message.chat.id,
            final_text,
            reply_to=message.message_id
        )

    except Exception as e:
        if wait_msg:
            try:
                bot.delete_message(message.chat.id, wait_msg.message_id)
            except:
                pass

        bot.reply_to(message, f"❌ <b>Error analyzing image</b>\n\n{str(e)}")

# ============== RUN ==============
if __name__ == "__main__":
    print("🤖 EcoRecycle Bot is running...")
    print("📍 Location tracking enabled")
    print("♻️ Recycling centers loaded")
    print("💬 Chat mode active")
    bot.infinity_polling()