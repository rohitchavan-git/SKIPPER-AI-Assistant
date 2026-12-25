"""Exact sums for real-life questions: he never works numbers out in his head.

The brain writes the sum (`>> calc ...`, or a calc action on screen) and this works it out with exact
fractions, then says it with the working, in your language:

    avg 10@3200 5@2900        10 × ₹3,200 + 5 × ₹2,900 = ₹46,500 for 15 shares: average ₹3,100 a share.
    change 3200 2900          ₹3,200 to ₹2,900: down ₹300, that's 9.38% down.
    pnl 10@3200 2950          10 × (₹2,950 − ₹3,200) = a loss of ₹2,500 (7.81%).
    emi 500000 9.5 60         EMI ₹10,500.93 a month for 60 months ...
    gst 1000 18               18% GST on ₹1,000 is ₹180; total ₹1,180.
    split 2400 4              ₹2,400 split 4 ways is ₹600 each.
    (10*3200 + 5*2900) / 15   (10 × 3200 + 5 × 2900) / 15 = 3,100

Numbers may be written 3,200 or ३२००, with ₹, lakh or crore. Nothing is run as code: the sum is parsed
and only numbers, + − × ÷, powers, percentages and brackets are allowed. Amounts use Indian grouping
(1,00,000).
"""

from __future__ import annotations

import ast
import operator
import re
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction

MAX_LEN = 200
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUM = r"\d[\d,]*(?:\.\d+)?"


class CalcError(ValueError):
    """The sum can't be worked out. The message is short enough to say."""


WORDS = {
    "avg": {"en": "{work} = {total} for {qty} shares: average {avg} a share.",
            "hi": "{work} = {total}, {qty} शेयर के लिए: औसत {avg} प्रति शेयर।",
            "mr": "{work} = {total}, {qty} शेअरसाठी: सरासरी {avg} प्रति शेअर.",
            "hinglish": "{work} = {total}, {qty} shares ke liye: average {avg} per share."},
    "change": {"en": "{a} to {b}: {dir} {diff}, that's {pct}% {dir}.",
               "hi": "{a} से {b}: {diff} {dir}, यानी {pct}% {dir}।",
               "mr": "{a} पासून {b}: {diff} {dir}, म्हणजे {pct}% {dir}.",
               "hinglish": "{a} se {b}: {diff} {dir}, yaani {pct}% {dir}."},
    "up": {"en": "up", "hi": "बढ़ा", "mr": "वाढ", "hinglish": "upar"},
    "down": {"en": "down", "hi": "घटा", "mr": "घट", "hinglish": "neeche"},
    "same": {"en": "{a} to {b}: no change.", "hi": "{a} से {b}: कोई बदलाव नहीं।", "mr": "{a} पासून {b}: काही बदल नाही.",
             "hinglish": "{a} se {b}: koi change nahi."},
    "pnl": {"en": "{work} = a {kind} of {amt} ({pct}%).", "hi": "{work} = {amt} का {kind} ({pct}%)।",
            "mr": "{work} = {amt} {kind} ({pct}%).", "hinglish": "{work} = {amt} ka {kind} ({pct}%)."},
    "profit": {"en": "profit", "hi": "मुनाफ़ा", "mr": "नफा", "hinglish": "profit"},
    "loss": {"en": "loss", "hi": "नुकसान", "mr": "तोटा", "hinglish": "loss"},
    "emi": {"en": "EMI {emi} a month for {n} months. You pay {total} in all, {interest} of it interest.",
            "hi": "EMI {emi} महीना, {n} महीनों तक। कुल {total}, जिसमें {interest} ब्याज।",
            "mr": "EMI {emi} दरमहा, {n} महिने. एकूण {total}, त्यात {interest} व्याज.",
            "hinglish": "EMI {emi} mahina, {n} mahine tak. Total {total}, jisme {interest} interest."},
    "gst": {"en": "{rate}% GST on {amt} is {tax}; total {total}.", "hi": "{amt} पर {rate}% GST {tax} है; कुल {total}।",
            "mr": "{amt} वर {rate}% GST {tax}; एकूण {total}.", "hinglish": "{amt} pe {rate}% GST {tax} hai; total {total}."},
    "split": {"en": "{amt} split {n} ways is {each} each.", "hi": "{amt} को {n} में बाँटें तो हर एक के {each}।",
              "mr": "{amt} {n} जणांत वाटले तर प्रत्येकी {each}.",
              "hinglish": "{amt} ko {n} mein baante toh har ek ke {each}."},
    "error": {"en": "I couldn't work that out: {why}.", "hi": "यह हिसाब नहीं लगा पाया: {why}।",
              "mr": "हा हिशोब करता आला नाही: {why}.", "hinglish": "Yeh hisaab nahi laga paaya: {why}."},
}


def _w(key: str, lang: str, **kw) -> str:
    table = WORDS[key]
    return table.get(lang, table["en"]).format(**kw)


# ---- numbers in and out --------------------------------------------------------------------------

def number(text: str) -> Fraction:
    """'3,200', '₹3,200.50', '३२००', '1.5 lakh', '2 crore' as an exact number."""
    t = (text or "").translate(_DIGITS).strip().lower()
    t = re.sub(r"[₹\s]|^(?:rs\.?|inr)", "", t)
    scale = 1
    for word, k in (("lakh", 100_000), ("lac", 100_000), ("लाख", 100_000), ("crore", 10_000_000),
                    ("cr", 10_000_000), ("करोड़", 10_000_000), ("करोड", 10_000_000), ("कोटी", 10_000_000)):
        if t.endswith(word):
            t, scale = t[: -len(word)], k
            break
    t = t.replace(",", "")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", t):
        raise CalcError(f"{text!r} isn't a number")
    return Fraction(t) * scale


def _decimal(x: Fraction, places: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 60
        d = Decimal(x.numerator) / Decimal(x.denominator)
        return d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def grouped(n: int) -> str:
    """Indian grouping: 4650000 → 46,50,000."""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    return ("-" if n < 0 else "") + s


def show(x: Fraction, money: bool = False, places: int = 2) -> str:
    """₹3,100 · ₹1,466.67 · 9.38 · 46,500: at most `places` decimals, none when it's whole."""
    d = _decimal(x, places)
    whole = int(d)
    frac = abs(d - whole)
    text = grouped(whole) if whole or not d.is_signed() else "-0"
    if frac:
        text += str(frac.normalize() if not money else frac.quantize(Decimal("0.01")))[1:]
    if money:
        return ("-₹" + text[1:]) if text.startswith("-") else "₹" + text
    return text


def _pct(x: Fraction) -> str:
    return show(abs(x), places=2)


# ---- the sum itself ---------------------------------------------------------------------------------

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.Pow: operator.pow}


def _eval(node: ast.AST) -> Fraction:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Fraction(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval(node.operand)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, (ast.Div, ast.Mod)) and b == 0:
            raise CalcError("it divides by zero")
        if isinstance(node.op, ast.Pow):
            if b.denominator != 1 or abs(b) > 600 or abs(a) > 10 ** 12:
                raise CalcError("that power is too big")
            return a ** int(b)
        return _OPS[type(node.op)](a, b)
    raise CalcError("only numbers, + - × ÷, powers, % and brackets")


def _normal(expr: str) -> str:
    t = expr.translate(_DIGITS)
    t = re.sub(r"(?<=\d),(?=\d)", "", t)
    t = re.sub(r"₹|\brs\.?\s*|\binr\b", "", t, flags=re.I)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac|लाख)", r"(\1*100000)", t, flags=re.I)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(?:crore|करोड़|करोड|कोटी)", r"(\1*10000000)", t, flags=re.I)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*(?:of|का|की|के|चा|ची|चे)\s*", r"(\1/100)*", t, flags=re.I)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", t)
    t = t.replace("×", "*").replace("÷", "/").replace("^", "**").replace("−", "-")
    t = re.sub(r"(?<=[\d)])\s*[xX]\s*(?=[\d(])", "*", t)
    t = re.sub(r"\b(?:times|into|गुणा|गुणिले)\b", "*", t)
    return t


def evaluate(expr: str) -> Fraction:
    """The exact value of a sum such as '(10*3200 + 5*2,900) / 15' or '18% of 1250'."""
    if len(expr) > MAX_LEN:
        raise CalcError("that's too long")
    try:
        tree = ast.parse(_normal(expr), mode="eval")
    except SyntaxError:
        raise CalcError("that isn't a sum I can read") from None
    return _eval(tree)


# ---- the everyday formulas ------------------------------------------------------------------------

_LOT = re.compile(rf"({_NUM})\s*(?:@|at|×|x)\s*₹?\s*({_NUM})", re.I)


def _lots(text: str) -> list[tuple[Fraction, Fraction]]:
    lots = [(number(q), number(p)) for q, p in _LOT.findall(text.translate(_DIGITS))]
    if not lots:
        raise CalcError("write it as quantity@price, such as 10@3200")
    return lots


def _nums(text: str, n: int) -> list[Fraction]:
    found = re.findall(rf"-?{_NUM}(?:\s*(?:lakh|lac|crore))?", text.translate(_DIGITS), re.I)
    if len(found) != n:
        raise CalcError(f"it needs {n} numbers")
    return [number(f) for f in found]


def worked(arg: str, lang: str = "en") -> tuple[str, bool]:
    """(the result to say, with its working, in your language; whether it could be worked out)."""
    try:
        return _answer(arg.strip(), lang), True
    except CalcError as e:
        return _w("error", lang, why=str(e)), False


def answer(arg: str, lang: str = "en") -> str:
    return worked(arg, lang)[0]


def _answer(arg: str, lang: str) -> str:
    name, _, rest = arg.partition(" ")
    kind = name.lower()
    if kind in {"avg", "average"}:
        lots = _lots(rest)
        qty = sum(q for q, _ in lots)
        if qty == 0:
            raise CalcError("there are no shares")
        total = sum(q * p for q, p in lots)
        work = " + ".join(f"{show(q)} × {show(p, True)}" for q, p in lots)
        return _w("avg", lang, work=work, total=show(total, True), qty=show(qty), avg=show(total / qty, True))
    if kind == "change":
        a, b = _nums(rest, 2)
        if a == 0:
            raise CalcError("it starts from zero")
        if a == b:
            return _w("same", lang, a=show(a, True), b=show(b, True))
        way = _w("up" if b > a else "down", lang)
        return _w("change", lang, a=show(a, True), b=show(b, True), dir=way, diff=show(abs(b - a), True),
                  pct=_pct((b - a) / a * 100))
    if kind in {"pnl", "profit", "loss"}:
        lots = _lots(rest)
        (qty, buy), now = lots[0], _nums(_LOT.sub("", rest.translate(_DIGITS)), 1)[0]
        amount = qty * (now - buy)
        work = f"{show(qty)} × ({show(now, True)} − {show(buy, True)})"
        return _w("pnl", lang, work=work, kind=_w("profit" if amount >= 0 else "loss", lang),
                  amt=show(abs(amount), True), pct=_pct((now - buy) / buy * 100) if buy else "0")
    if kind == "emi":
        principal, rate, months = _nums(rest, 3)
        if months <= 0 or months.denominator != 1 or months > 600:
            raise CalcError("the months must be a whole number up to 600")
        r = rate / 1200
        n = int(months)
        emi = principal / n if r == 0 else principal * r * (1 + r) ** n / ((1 + r) ** n - 1)
        total = emi * n
        return _w("emi", lang, emi=show(emi, True), n=n, total=show(total, True),
                  interest=show(total - principal, True))
    if kind == "gst":
        amount, rate = _nums(rest, 2)
        tax = amount * rate / 100
        return _w("gst", lang, rate=show(rate), amt=show(amount, True), tax=show(tax, True),
                  total=show(amount + tax, True))
    if kind == "split":
        amount, people = _nums(rest, 2)
        if people <= 0:
            raise CalcError("it needs at least one person")
        return _w("split", lang, amt=show(amount, True), n=show(people), each=show(amount / people, True))
    value = evaluate(arg)
    money = bool(re.search(r"₹|\brs\b|rupee|रुपय", arg, re.I))
    shown = re.sub(r"\s*\*\s*", " × ", re.sub(r"\s*/\s*", " / ", " ".join(arg.split())))
    return f"{shown} = {show(value, money)}"
