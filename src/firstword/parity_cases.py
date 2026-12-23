"""Hand-written awkward texts for the Python-vs-phone check. CLINC validation is pure ASCII, so it cannot
exercise accents, emoji, other scripts or odd spacing."""
CASES = [
    "", " ", "?!", "...", "🙂🙂", "👍🏽", "🙂 thanks 🙂", "i lost my card 😭😭 help",
    "Don’t  STOP!!", "rock 'n' roll", "my_card's 'lost'", "“what’s my balance”", "it's Nikhil's card", "'''", "o'clock'", "''quoted''",
    "Café №5 ²", "İstanbul ΟΔΟΣ", "naïve façade résumé", "Straße GROSS", "crème brûlée recipe", "e\u0301clair recipe", "Ångström Ünïcödé", "ﬁnd my phone",
    "नमस्ते मेरा कार्ड खो गया", "mera card kho gaya hai please block karo", "मेरा balance कितना है", "sir kindly do the needful, card is not working",
    "我的卡丢了", "カードをなくしました", "카드를 잃어버렸어요", "بطاقتي ضاعت", "где мой заказ",
    "transfer $1,250.50 to savings", "pay ₹500 on 12/05/2026", "what is 15% of 80?", "flight AI-202 @ 6:30pm", "½ cup of sugar", "①②③", "x² + y²",
    "tabs\tand\nnew\r\nlines", "  lots   of    space  ", "zero\u200bwidth\u00a0space", "soft\u00adhyphen",
    "https://example.com/a?b=c&d=1", "user@example.com", "#card_lost", "C++ vs C#", "ALL CAPS WHERE IS MY CARD",
    "a" * 100, "a" * 101, "supercalifragilistic" * 6,
    "i lost my card and need help right now " * 128, "word " * 62, "word " * 63,
]
