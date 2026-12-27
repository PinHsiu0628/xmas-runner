"""Every message in two languages: Chinese, or English with XMAS_LANG=en (Play.command and Check.command set it)."""
import os
EN = os.environ.get('XMAS_LANG', '').lower().startswith('en')
def w(zh, en): return en if EN else zh
