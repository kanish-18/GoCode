import io
import sqlite3
import uuid
from datetime import datetime
import qrcode
import streamlit as st

st.set_page_config(page_title="GoCode — Dynamic QR & Analytics", layout="wide")

DB_PATH = "gocode.db"


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS qr_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                short_code TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                qr_type TEXT DEFAULT 'dynamic',
                destination_url TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS scan_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                qr_id INTEGER NOT NULL,
                device_info TEXT,
                scanned_at TEXT NOT NULL,
                FOREIGN KEY (qr_id) REFERENCES qr_codes(id)
            );
            """
        )


init_db()

# --- 1. HANDLE QR SCAN REDIRECT (?go=<code>) ---
params = st.query_params
if "go" in params:
    code = params["go"]
    db = get_db()
    qr = db.execute("SELECT * FROM qr_codes WHERE short_code = ?", (code,)).fetchone()
    if qr:
        ua = st.context.headers.get("User-Agent", "Unknown")
        device = "iPhone/iOS" if "iPhone" in ua else "Android" if "Android" in ua else "Desktop"
        db.execute(
            "INSERT INTO scan_events (qr_id, device_info, scanned_at) VALUES (?, ?, ?)",
            (qr["id"], device, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        db.commit()
        st.success(f"Redirecting to {qr['destination_url']}...")
        st.markdown(
            f'<meta http-equiv="refresh" content="0; url={qr["destination_url"]}">',
            unsafe_allow_html=True,
        )
        st.link_button("Open Link Now", qr["destination_url"])
        st.stop()
    else:
        st.error("Invalid or expired GoCode QR link.")
        st.stop()

# --- 2. MAIN GOCODE ANALYTICS DASHBOARD ---
st.title("GoCode — Dynamic QR & Analytics Platform")

with st.sidebar:
    st.header("Settings")
    app_url = st.text_input(
        "Your Deployed App URL",
        value="https://gocode.streamlit.app",
        help="Streamlit Cloud-la deploy panna apram kidaikira live URL-a inga podunga.",
    )
    st.caption("Local test-ku `http://localhost:8501` use pannalaam.")

# Create QR Form
with st.expander("Create New GoCode QR", expanded=True):
    c1, c2, c3, c4 = st.columns([2, 3, 1.5, 1.5])
    title = c1.text_input("Campaign Title", placeholder="College Event QR")
    dest_url = c2.text_input("Destination URL", placeholder="https://example.com")
    qr_type = c3.selectbox("Type", ["dynamic", "static"])
    c4.write("")
    c4.write("")
    if c4.button("Generate QR", use_container_width=True):
        if dest_url.strip():
            code = uuid.uuid4().hex[:6]
            with get_db() as db:
                db.execute(
                    "INSERT INTO qr_codes (short_code, title, qr_type, destination_url, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        code,
                        title.strip() or "Untitled GoCode",
                        qr_type,
                        dest_url.strip(),
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
            st.rerun()

db = get_db()
qrs = db.execute("SELECT * FROM qr_codes ORDER BY id DESC").fetchall()
scans = db.execute("SELECT * FROM scan_events ORDER BY id DESC").fetchall()

# Top 4 KPIs
k1, k2, k3, k4 = st.columns(4)
k1.metric("Total QRs", len(qrs))
k2.metric("Total Scans", len(scans))
k3.metric("Dynamic QRs", sum(1 for q in qrs if q["qr_type"] == "dynamic"))
k4.metric("Mobile Scans", sum(1 for s in scans if s["device_info"] in ("iPhone/iOS", "Android")))

st.divider()

# Charts Row
ch1, ch2 = st.columns(2)
with ch1:
    st.subheader("Scans by Device")
    if scans:
        dev_counts = {}
        for s in scans:
            dev_counts[s["device_info"]] = dev_counts.get(s["device_info"], 0) + 1
        st.bar_chart(dev_counts)
    else:
        st.info("No scans yet. Create a QR and scan it!")

with ch2:
    st.subheader("Scans Over Time")
    if scans:
        day_counts = {}
        for s in scans:
            day = s["scanned_at"][:10]
            day_counts[day] = day_counts.get(day, 0) + 1
        st.line_chart(day_counts)
    else:
        st.info("Scan activity chart will appear here.")

st.divider()

# Manage & Download QR Codes + Live Edit
st.subheader("Your GoCode Links")
for q in qrs:
    col1, col2, col3, col4 = st.columns([2.5, 1.2, 2.5, 1.3])
    scan_link = f"{app_url.rstrip('/')}/?go={q['short_code']}" if q["qr_type"] == "dynamic" else q["destination_url"]

    img = qrcode.make(scan_link)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    col1.markdown(f"**{q['title']}** (`{q['qr_type']}`)\n\nTarget: `{q['destination_url']}`")
    col2.image(buf.getvalue(), width=95)

    if q["qr_type"] == "dynamic":
        new_target = col3.text_input("Update Target URL", value=q["destination_url"], key=f"edit_{q['short_code']}")
        if col3.button("Save New URL", key=f"btn_{q['short_code']}"):
            with get_db() as db:
                db.execute("UPDATE qr_codes SET destination_url = ? WHERE short_code = ?", (new_target.strip(), q["short_code"]))
            st.success("Destination updated!")
            st.rerun()
    else:
        col3.caption("Static QR (URL fixed)")

    col4.download_button(
        "Download PNG",
        data=buf.getvalue(),
        file_name=f"gocode_{q['short_code']}.png",
        mime="image/png",
        key=f"dl_{q['short_code']}",
    )