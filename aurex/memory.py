import sqlite3
import re
from pathlib import Path
from contextlib import contextmanager

DB = Path(__file__).resolve().parent.parent / "aurex_memory.db"

@contextmanager
def connection():
    con = sqlite3.connect(DB, timeout=10)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        yield con
        con.commit()
    finally:
        con.close()

def init_db():
    with connection() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL CHECK(role IN ('user','assistant')),
            content TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS memories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact TEXT NOT NULL UNIQUE,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    # Seed the user's explicitly established identity and address preference.
    with connection() as con:
        con.execute("DELETE FROM memories WHERE lower(fact) LIKE '%thanos%'")
        con.execute("DELETE FROM memories WHERE lower(fact) LIKE 'user%name%'")
    save_memory("User's name is Tanuj.")
    save_memory("Address the user as Boss occasionally; do not overuse the title.")
    save_memory("User prefers natural, fluent, context-aware communication without repetitive greetings or robotic phrasing.")

def add_message(role: str, content: str):
    if role not in ("user", "assistant"):
        raise ValueError("Invalid conversation role")
    content = str(content).strip()[:4000]
    if not content:
        return
    with connection() as con:
        con.execute("INSERT INTO messages(role,content) VALUES(?,?)", (role, content))

def recent_messages(limit: int = 12):
    limit = max(0, min(int(limit), 30))
    with connection() as con:
        rows = con.execute(
            "SELECT role,content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [{"role": role, "content": content} for role, content in reversed(rows)]

def save_memory(fact: str):
    fact = str(fact).strip()[:500]
    if fact:
        with connection() as con:
            con.execute("INSERT OR IGNORE INTO memories(fact) VALUES(?)", (fact,))

def get_memories(limit: int = 30):
    with connection() as con:
        rows = con.execute(
            "SELECT fact FROM memories ORDER BY id DESC LIMIT ?",
            (max(0, min(int(limit), 100)),)
        ).fetchall()
    return [row[0] for row in rows]

def clear_history():
    with connection() as con:
        con.execute("DELETE FROM messages")

# Knowledge base tables are separate from personal memories.
def save_knowledge(domain: str, query: str, title: str, url: str, notes: str, digest: str, embedding=None):
    with connection() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS knowledge(
            id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT NOT NULL, query TEXT NOT NULL,
            title TEXT NOT NULL, url TEXT NOT NULL UNIQUE, notes TEXT NOT NULL,
            digest TEXT NOT NULL, embedding TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        try: con.execute("ALTER TABLE knowledge ADD COLUMN embedding TEXT")
        except sqlite3.OperationalError: pass
        con.execute("INSERT OR IGNORE INTO knowledge(domain,query,title,url,notes,digest,embedding) VALUES(?,?,?,?,?,?,?)",
                    (domain,query,title,url,notes,digest,embedding))

def search_knowledge(query: str, limit: int = 5, query_embedding=None):
    words = [w for w in re.findall(r"[\w-]+", query.lower()) if len(w) > 2][:8]
    with connection() as con:
        try:
            con.execute("CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT NOT NULL, query TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL UNIQUE, notes TEXT NOT NULL, digest TEXT NOT NULL, embedding TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
            try: con.execute("ALTER TABLE knowledge ADD COLUMN embedding TEXT")
            except sqlite3.OperationalError: pass
            rows = con.execute("SELECT domain,title,url,notes,created_at,embedding FROM knowledge ORDER BY created_at DESC LIMIT 500").fetchall()
        except sqlite3.OperationalError:
            return []
    scored=[]
    for r in rows:
        lexical=sum(1 for w in words if w in (r[1]+" "+r[3]).lower())
        semantic=0.0
        if query_embedding and r[5]:
            try:
                import math, json
                a=query_embedding; b=json.loads(r[5]); dot=sum(x*y for x,y in zip(a,b))
                na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(y*y for y in b))
                semantic=dot/(na*nb) if na and nb else 0.0
            except Exception: pass
        score=semantic*3.0+lexical*0.15
        if score>0: scored.append((score,r))
    scored.sort(key=lambda x:x[0], reverse=True)
    return [{"domain":r[0],"title":r[1],"url":r[2],"notes":r[3],"created_at":r[4]} for _,r in scored[:max(1,min(limit,10))]]

def log_research(query: str, domain: str, saved: int, status: str):
    with connection() as con:
        con.execute("CREATE TABLE IF NOT EXISTS research_log(id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT, domain TEXT, saved INTEGER, status TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
        con.execute("INSERT INTO research_log(query,domain,saved,status) VALUES(?,?,?,?)", (query,domain,saved,status))

def recent_research(limit: int = 20):
    with connection() as con:
        try:
            rows=con.execute("SELECT query,domain,saved,status,created_at FROM research_log ORDER BY id DESC LIMIT ?",(max(1,min(limit,50)),)).fetchall()
        except sqlite3.OperationalError: return []
    return [{"query":r[0],"domain":r[1],"saved":r[2],"status":r[3],"created_at":r[4]} for r in rows]

# Auto-capture only explicit, low-risk preference/learning statements; never credentials.
def auto_capture_user_memory(text: str):
    """Capture explicit, low-risk profile/preferences and corrections."""
    import re
    value = text.strip()
    if not value or re.search(r"(?i)(password|passwd|api[_ -]?key|token|secret|otp|private key|credit card)", value):
        return False

    # Explicit identity corrections take precedence over earlier mistaken/joking names.
    correction = re.match(r"(?i)^(?:no[, ]*)?(?:it'?s|it is)\s+([A-Za-z][A-Za-z'-]{0,30})\s+not\s+[A-Za-z][A-Za-z'-]{0,30}[.! ]*$", value)
    if correction:
        name = correction.group(1).strip()
        with connection() as con:
            con.execute("DELETE FROM memories WHERE fact LIKE 'User%name%'")
        save_memory(f"User's name is {name}.")
        return True
    m = re.match(r"(?i)^(?:no[, ]*)?(?:it's|it is|my name is)\s+([A-Za-z][A-Za-z .'-]{0,50})[.! ]*$", value)
    if m:
        name = m.group(1).strip().rstrip(".! ")
        if name:
            with connection() as con:
                con.execute("DELETE FROM memories WHERE fact LIKE 'User%name%'")
            save_memory(f"User's name is {name}.")
            return True

    m = re.match(r"(?i)^(?:from now on[, ]*)?(?:call me|address me as)\s+([A-Za-z][A-Za-z .'-]{0,40})[.! ]*$", value)
    if m:
        preferred = m.group(1).strip().rstrip(".! ")
        if preferred:
            with connection() as con:
                con.execute("DELETE FROM memories WHERE fact LIKE 'Address the user%'")
            save_memory(f"Address the user as {preferred}; use it naturally and not in every sentence.")
            return True

    lower = value.lower()
    language_match = re.search(r"(?i)\bspeak (?:to me )?in (english|hindi|hinglish)\b", value)
    if language_match:
        language = language_match.group(1).lower()
        save_memory(f"Current preferred response language: {language}. Follow the user's latest language instruction.")
        return True
    if any(phrase in lower for phrase in ("improve your communication", "improve everything", "be more natural", "speak more naturally")):
        save_memory("Communication feedback: be more natural, fluent, context-aware, concise when appropriate, less repetitive, and follow language instructions exactly.")
        return True

    patterns = [r"(?i)^(?:remember|please remember|from now on|i prefer|my preference is|i like|i don't like)\b"]
    if any(re.search(p, value) for p in patterns) and len(value) <= 300:
        save_memory("User preference/instruction: " + value)
        return True
    return False
