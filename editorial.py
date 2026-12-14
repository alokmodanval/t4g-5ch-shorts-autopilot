"""Editorial review scripts, original scene artwork, and render validation."""

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageStat


REVIEW_STORIES = {
    "ch1_t4g": (
        "Passkeys Explained", "Password ki jagah passkey kaise kaam karti hai?",
        "https://fidoalliance.org/passkeys/",
        (
            ("Password ka shortcut?", "PASSKEYS", "Password type kiye bina account khul gaya. Aapke phone ne website ko kya bheja? Fingerprint nahi. Jawab ek digital signature hai."),
            ("Do alag keys", "KEY PAIR", "Passkey banate waqt ek public key website ko milti hai. Matching private key aapke credential provider ke paas secure rehti hai."),
            ("Sign-in ka moment", "SIGNED CHALLENGE", "Website ek fresh challenge bhejti hai. Phone par unlock karte hi private key us challenge ko sign karti hai. Site public key se signature check karti hai."),
            ("Phishing se kaise bache?", "SITE BINDING", "Lookalike website ka address alag hai. Passkey original site se bound hoti hai. Agli baar sign-in settings kholna, passkey ka option check karna."),
        ),
    ),
    "ch2_tools4genz": (
        "Git Bisect Regression Demo", "Bug kis commit mein aaya? Git bisect demo",
        "https://git-scm.com/docs/git-bisect",
        (
            ("Bug kab aaya?", "GIT BISECT", "Kal test pass tha, aaj fail hai. Agar beech mein kai commits hain, Git bisect aapko suspect commits step by step narrow karne deta hai."),
            ("Dono ends mark karo", "GOOD AND BAD", "Git bisect start chalao. Current broken commit ko good mat mark karo. Git bisect bad chalao, phir last known working commit ko good mark karo."),
            ("Test, label, repeat", "git bisect bad", "Git beech ka commit checkout karega. Wahi test chalao. Pass ho to git bisect good. Fail ho to git bisect bad. Git next suspect choose karega."),
            ("Culprit mil gaya", "git bisect reset", "Jab Git first bad commit bataye, uska diff kholo aur change dekho. Kaam khatam ho to git bisect reset se original checkout par laut aao."),
        ),
    ),
    "ch3_edu": (
        "Light Before Thunder", "Bijli pehle dikhti hai, garaj baad mein kyun?",
        "https://www.weather.gov/safety/lightning-science-thunder",
        (
            ("Flash abhi, garaj baad mein?", "LIGHT VS SOUND", "Aasman chamka, lekin garaj teen second baad aayi. Ek hi lightning event se dono signals nikle. Phir ek pehle kaise pahunch gaya?"),
            ("Same event, do speeds", "Light arrives first", "Itni chhoti doori par roshni lagbhag turant dikh jaati hai. Awaaz hawa mein kareeb teen sau chalis meter prati second chalti hai."),
            ("Teen second ka example", "3 s × 340 m/s ≈ 1 km", "Distance ka rough estimate chahiye? Teen second ko teen sau chalis meter prati second se multiply karo. Jawab lagbhag ek kilometer hai."),
            ("Exam takeaway", "d ≈ v × Δt", "Formula yaad rakho, distance barabar speed times time. Aur real storm mein garaj sunai de, to ginti karne ke bajay turant safe shelter lo."),
        ),
    ),
    "ch4_sheru": (
        "Sheru Story Sound Design", "Sheru ka echo scene | Ek sound cue se suspense kaise banta hai?",
        "",
        (
            ("Pul ke neeche kaun?", "THE ECHO BRIDGE", "Sheru ke pul wale scene mein suspense sirf ek audio cue se ban sakta hai. Sheru pukarta hai, koi hai? Aur thodi der baad wahi line laut aati hai."),
            ("Ek chhota test", "CLAP ONCE", "Agar aap aisa scene edit kar rahe ho, pehli line dry rakho. Phir usi voice ki copy thodi der baad aur halki volume par chalao."),
            ("Pathar ne sach bataya", "SOUND BOUNCES", "Reveal ko sound se thoda baad mein rakho. Tab frame mein pathar ki deewar dikhao. Audience ko samajh aayega ki doosri awaaz asal mein echo thi."),
            ("Darr gaya, sawaal reh gaya", "STAY CURIOUS", "Apne agle story edit mein do versions suno. Ek mein echo reveal se pehle rakho, doosre mein baad. Suspense ka farq bina extra dialogue ke sunai dega."),
        ),
    ),
}


def review_plan(channel: str, verse: dict | None = None) -> dict:
    if channel == "ch5_dharma":
        if verse is None or verse["ref"] != "Rigveda 1.3.1":
            raise ValueError("The review episode requires the verified Rigveda 1.3.1 entry")
        topic = verse["ref"]
        title = "ऋग्वेद 1.3.1 | अश्विनों का पहला आह्वान"
        source = ""
        rows = (
            ("Mantra suno", "अश्विनों का आह्वान", verse["devanagari"]),
            ("Do shabd, ek chitra", "अश्विना • द्रवत्पाणी", "अश्विना यानी अश्विन युगल। द्रवत्पाणी में उनके फुर्तीले हाथों का चित्र मिलता है। यह ऋग्वेद के प्रथम मंडल के तीसरे सूक्त का पहला मंत्र है।"),
            ("Anuvaad ka saar", "अर्पण स्वीकार करने का निवेदन", "ग्रिफ़िथ के अनुवाद में यजमान तेजस्वी अश्विनों को बुलाता है और यज्ञ का अन्न स्वीकार करने का निवेदन करता है।"),
            ("Mantra ko phir padhein", "मूल पाठ • ऋग्वेद १.३.१", "एक बार फिर मूल पंक्ति पढ़िए। पहले संबोधन पहचानिए, फिर सुनिए कि कवि उनसे क्या स्वीकार करने को कहता है। पाठ और अनुवाद के स्रोत विवरण में हैं।"),
        )
    else:
        topic, title, source, rows = REVIEW_STORIES[channel]
    return {
        "topic_short": topic,
        "hud_tag": topic,
        "yt_title": title + " #Shorts",
        "yt_description": title,
        "yt_tags": ["Shorts", topic],
        "source_urls": list(verse.get("sources", [])) if verse else ([source] if source else []),
        "beats": [
            {
                "id": f"b{index}", "kicker": label, "title_top": heading,
                "title_accent": "", "spoken": spoken, "caption_lines": [heading],
            }
            for index, (label, heading, spoken) in enumerate(rows, 1)
        ],
    }


PALETTES = {
    "ch1_t4g": ((5, 14, 35), (16, 72, 125), "#5ad5ff", "#ff7a75"),
    "ch2_tools4genz": ((5, 27, 31), (18, 90, 76), "#6effba", "#6ddaff"),
    "ch3_edu": ((17, 14, 44), (54, 51, 125), "#a6bfff", "#ffc167"),
    "ch4_sheru": ((14, 33, 57), (37, 110, 100), "#ffe083", "#f69968"),
    "ch5_dharma": ((25, 13, 31), (119, 58, 39), "#ffda8d", "#f99462"),
}


def _lion(draw: ImageDraw.ImageDraw, beat: int) -> None:
    x, y = 360, 625
    for petal in range(14):
        angle = petal * math.tau / 14
        px, py = x + 119 * math.cos(angle), y + 119 * math.sin(angle)
        draw.ellipse((px - 45, py - 45, px + 45, py + 45), fill="#a45639")
    for side in (-1, 1):
        ex = x + side * 90
        draw.ellipse((ex - 41, y - 127, ex + 41, y - 56), fill="#f2af55")
        draw.ellipse((ex - 25, y - 114, ex + 25, y - 68), fill="#e68069")
    draw.ellipse((x-123, y-111, x+123, y+119), fill="#ffc36d", outline="#6f3c39", width=5)
    for side in (-1, 1):
        ex = x + side * 47
        draw.ellipse((ex-13, y-20, ex+13, y+11), fill="#39273a")
        draw.ellipse((ex-4, y-15, ex+4, y-7), fill="#fff2d3")
    draw.ellipse((x-68, y+17, x+68, y+81), fill="#ffe4a8")
    draw.polygon([(x-18, y+29), (x+18, y+29), (x, y+47)], fill="#594046")
    if beat in (0, 1):
        draw.ellipse((x-11, y+50, x+11, y+70), fill="#784044")
    else:
        draw.arc((x-27, y+39, x+27, y+72), 10, 170, fill="#784044", width=4)


def draw_scene(channel: str, beat: int, target: Path, *, landscape: bool = False) -> None:
    """Create an original portrait or landscape panel without remote image dependencies."""
    base, glow, ink, detail = PALETTES[channel]
    size = (1280, 720) if landscape else (720, 1280)
    w, h = size
    img = Image.new("RGB", size)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = max(0.0, 1.0 - abs(y / h - 0.47) * 2.3)
        draw.line((0, y, w, y), fill=tuple(round(a + (b-a) * t) for a, b in zip(base, glow)))
    for x in range(40, w, 58):
        for y in range(120, h-60, 58):
            shift = (x * 13 + y * 7 + beat * 113) % 31
            if shift < 11:
                draw.ellipse((x, y, x+3+shift//4, y+3+shift//4), fill=ink)
    cx, cy = w//2, int(h*.48)
    if channel == "ch4_sheru" and not landscape:
        for offset in range(-2, 3):
            px = 360 + offset * 145
            draw.polygon([(px-118,1030), (px,700+abs(offset)*34), (px+120,1030)], fill="#20565d")
        draw.arc((110, 425, 610, 925), 178, 356, fill=ink, width=5)
        draw.arc((75, 390, 645, 960), 196 + 13 * beat, 310 + 11 * beat, fill=detail, width=4)
        _lion(draw, beat)
    elif channel == "ch3_edu":
        # Abstract signal paths. The verified example is drawn separately in the stage.
        for radius in (110, 155, 201):
            draw.arc((cx-radius, cy-radius, cx+radius, cy+radius),
                     200+beat*12, 355+beat*12, fill=ink, width=5)
        draw.line((cx-225, cy+104, cx-110, cy+12, cx-55, cy+68, cx+78, cy-88, cx+185, cy+24),
                  fill=detail, width=8, joint="curve")
    elif channel == "ch5_dharma":
        for radius in (87, 139, 190):
            draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=ink, width=3)
        draw.polygon([(cx,cy-103), (cx-52,cy+27), (cx,cy+79), (cx+52,cy+27)], fill=detail)
        draw.ellipse((cx-29,cy+66,cx+29,cy+99), fill=ink)
    else:
        for i in range(3):
            x = cx + (i-1) * 145
            y = cy + (-42 if (i+beat)%2 else 42)
            draw.rounded_rectangle((x-60,y-56,x+60,y+56), 22, outline=ink, width=5, fill=base)
            draw.line((x-29,y-11,x+29,y-11), fill=detail, width=5)
            draw.line((x-29,y+15,x+10,y+15), fill=ink, width=4)
            if i != 2:
                draw.ellipse((x+67,y-7,x+77,y+3), fill=detail)
    img.save(target, quality=93)


def verify_render(mp4: Path, frames: list[str], ffmpeg: str, duration: float, *, landscape: bool = False) -> None:
    if not frames:
        raise ValueError("Render has no review frames")
    dims = (1920, 1080) if landscape else (1080, 1920)
    for frame in frames:
        with Image.open(frame) as still:
            if still.size != dims or ImageStat.Stat(still.convert("L")).stddev[0] < 9:
                raise ValueError(f"Invalid or nearly blank review frame: {Path(frame).name}")
    ffprobe = Path(ffmpeg).with_name("ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe")
    probe = str(ffprobe) if ffprobe.is_file() else shutil.which("ffprobe")
    if probe:
        result = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
             "-of", "json", str(mp4)], check=True, capture_output=True, text=True, timeout=20,
        )
        info = json.loads(result.stdout)
        stream_types = {stream["codec_type"] for stream in info["streams"]}
        actual = float(info["format"]["duration"])
    else:
        res = subprocess.run([ffmpeg, "-hide_banner", "-i", str(mp4)], capture_output=True, text=True, timeout=20)
        m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
        actual = (int(m_dur[1]) * 3600 + int(m_dur[2]) * 60 + float(m_dur[3])) if m_dur else 0.0
        stream_types = set()
        if "Video:" in res.stderr:
            stream_types.add("video")
        if "Audio:" in res.stderr:
            stream_types.add("audio")
    if not {"video", "audio"} <= stream_types or abs(actual - duration) > 1.0:
        raise ValueError(f"Invalid streams or duration: {actual:.2f}s, expected {duration:.2f}s")
    audio = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(mp4), "-vn", "-af", "volumedetect", "-f", "null", "-"],
        check=True, capture_output=True, text=True, timeout=45,
    )
    volume = re.search(r"mean_volume:\s*(-?[\d.]+) dB", audio.stderr)
    if not volume or float(volume[1]) < -34:
        raise ValueError("Rendered audio is too quiet")
    ebur = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(mp4), "-af", "ebur128=peak=true", "-f", "null", "-"],
        check=True, capture_output=True, text=True, timeout=60,
    )
    m_i = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", ebur.stderr)
    m_tp = re.findall(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", ebur.stderr)
    if m_tp and float(m_tp[-1]) > -0.8:
        raise ValueError(f"Audio true peak clipping detected: {m_tp[-1]} dBTP")
    bd = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(mp4), "-vf", "blackdetect=d=0.3:pix_th=0.10", "-an", "-f", "null", "-"],
        check=True, capture_output=True, text=True, timeout=60,
    )
    if re.search(r"black_start:([\d.]+)", bd.stderr):
        raise ValueError("Unintended black frames detected by blackdetect")
