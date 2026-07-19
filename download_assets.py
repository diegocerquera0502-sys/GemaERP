import os
import urllib.request

BASE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "assets")
FONTS_DIR = os.path.join(BASE_DIR, "fonts")
FA_CSS_DIR = os.path.join(BASE_DIR, "fontawesome", "css")
FA_FONTS_DIR = os.path.join(BASE_DIR, "fontawesome", "webfonts")

os.makedirs(FONTS_DIR, exist_ok=True)
os.makedirs(FA_CSS_DIR, exist_ok=True)
os.makedirs(FA_FONTS_DIR, exist_ok=True)

# 1. Download FontAwesome
fa_version = "6.4.0"
fa_base_url = f"https://cdnjs.cloudflare.com/ajax/libs/font-awesome/{fa_version}"

# CSS
print("Downloading FontAwesome CSS...")
urllib.request.urlretrieve(f"{fa_base_url}/css/all.min.css", os.path.join(FA_CSS_DIR, "all.min.css"))

# Webfonts
fa_fonts = [
    "fa-solid-900.woff2",
    "fa-solid-900.ttf",
    "fa-regular-400.woff2",
    "fa-regular-400.ttf",
    "fa-brands-400.woff2",
    "fa-brands-400.ttf",
    "fa-v4compatibility.woff2",
    "fa-v4compatibility.ttf"
]

print("Downloading FontAwesome Webfonts...")
for font in fa_fonts:
    try:
        urllib.request.urlretrieve(f"{fa_base_url}/webfonts/{font}", os.path.join(FA_FONTS_DIR, font))
    except Exception as e:
        print(f"Failed to download {font}: {e}")

# 2. Download Google Fonts (Inter and Outfit)
# Google fonts returns different CSS based on User-Agent. To ensure we get WOFF2, we fake a modern browser.
import urllib.request

req = urllib.request.Request(
    'https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Outfit:wght@400;500;600;700;800&display=swap',
    data=None, 
    headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'
    }
)

print("Downloading Google Fonts CSS...")
with urllib.request.urlopen(req) as response:
    css_content = response.read().decode('utf-8')

# Now parse CSS to find all url() and download them
import re
urls = re.findall(r'url\((https://[^)]+)\)', css_content)

font_map = {}
for i, url in enumerate(urls):
    filename = f"font_{i}.woff2"
    font_map[url] = filename
    print(f"Downloading {filename}...")
    urllib.request.urlretrieve(url, os.path.join(FONTS_DIR, filename))
    css_content = css_content.replace(url, f"./{filename}")

with open(os.path.join(FONTS_DIR, "fonts.css"), "w", encoding="utf-8") as f:
    f.write(css_content)

print("All assets downloaded successfully.")
