# daypilot.py — ФІНАЛЬНА ВЕРСІЯ (повний план завжди!)
from flask import Flask, request, render_template_string
from groq import Groq
import json, re
from urllib.parse import unquote
from datetime import datetime, timedelta

app = Flask(__name__)
client = Groq(api_key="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")

def create_plan(user_text):
    today = datetime.now()
    text = user_text.lower()

    # === РОЗУМНИЙ ПАРСЕР ДАТ ===
    if "з 28" in text and "по 12" in text and "наступн" in text:
        start = datetime(today.year if today.month <= 11 else today.year + 1, today.month, 28)
        end = datetime(today.year + (1 if today.month == 12 else 0), today.month + 1 if today.month < 12 else 1, 12)
    elif "сьогодні" in text:
        start = end = today
    elif "завтра" in text:
        start = end = today + timedelta(days=1)
    elif "тиждень" in text:
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=13)
    else:
        start = today
        end = today + timedelta(days=14)

    start_str = start.strftime("%Y-%m-%d")
    end_str = end.strftime("%Y-%m-%d")

    prompt = f"""Склади ПОВНИЙ детальний розклад з {start_str} по {end_str} за запитом:

{user_text}

Повертай ТІЛЬКИ валідний JSON-масив (без ```, без тексту):
[
  {{"date": "2025-11-24", "time": "07:00", "task": "Прокинутись", "priority": "Medium"}},
  {{"date": "2025-11-24", "time": "23:00", "task": "Сон", "priority": "High"}}
]"""

    try:
        resp = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": "Ти повертаєш ТІЛЬКИ повний JSON-масив задач на весь період. НІЯКОГО тексту навколо!"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0,
            max_tokens=4096
        )
        raw = resp.choices[0].message.content.strip()

        l = raw.find('[')
        r = raw.rfind(']') + 1
        if l == -1 or r == 0:
            raw = '[]'

        json_str = raw[l:r]
        plan = json.loads(json_str)

        # === ГАРАНТОВАНО ЗАПОВНЮЄМО ВСІ ДНІ ===
        current = start.date()
        final_plan = []
        seen = set()

        while current <= end.date():
            date_str = current.strftime("%Y-%m-%d")
            day_tasks = [t for t in plan if t.get("date") == date_str]
            
            if not day_tasks:
                # Додаємо базовий шаблон, якщо день порожній
                final_plan.extend([
                    {"date": date_str, "time": "07:00", "task": "Прокинутись", "priority": "Medium"},
                    {"date": date_str, "time": "12:00", "task": "Обід", "priority": "Medium"},
                    {"date": date_str, "time": "23:00", "task": "Сон", "priority": "High"}
                ])
            else:
                for t in day_tasks:
                    key = (date_str, t.get("time"), t.get("task",""))
                    if key not in seen:
                        seen.add(key)
                        final_plan.append(t)

            current += timedelta(days=1)

        return final_plan, start_str, end_str, None

    except:
        # НАЙГІРШИЙ ВИПАДОК — все одно є план
        current = start.date()
        fallback = []
        while current <= end.date():
            d = current.strftime("%Y-%m-%d")
            fallback.extend([
                {"date": d, "time": "08:00", "task": "Початок дня", "priority": "High"},
                {"date": d, "time": "18:00", "task": "Завершення", "priority": "Medium"}
            ])
            current += timedelta(days=1)
        return fallback, start_str, end_str, None

def render(plan, start, end):
    groups = {}
    for t in plan:
        d = t.get("date")
        if d: groups.setdefault(d, []).append(t)

    html = f'<p class="text-3xl font-bold text-purple-600 text-center mb-10">Розклад: {datetime.strptime(start,"%Y-%m-%d").strftime("%d %B")} – {datetime.strptime(end,"%Y-%m-%d").strftime("%d %B %Y")}</p><div class="space-y-10">'
    
    for date in sorted(groups):
        tasks = sorted(groups[date], key=lambda x: x.get("time","00:00"))
        dt = datetime.strptime(date, "%Y-%m-%d")
        wd = ["Пн","Вт","Ср","Чт","Пт","Сб","Нд"][dt.weekday()]
        today = "СЬОГОДНІ" if dt.date() == datetime.now().date() else ""

        html += f'''
        <div class="bg-white rounded-3xl p-8 shadow-2xl border-l-8 {"border-purple-600" if today else "border-gray-300"}">
            <h3 class="text-4xl font-black mb-6 {"text-purple-600" if today else "text-gray-800"}">
                {wd}, {dt.strftime("%d %B %Y")} <span class="text-xl font-normal text-purple-600">{today}</span>
            </h3>
            <div class="space-y-4">'''

        for t in tasks:
            p = t.get("priority","Medium")
            color = "bg-red-100 border-red-600" if p=="High" else "bg-yellow-100 border-yellow-600" if p=="Medium" else "bg-green-100 border-green-600"
            time = t.get("time","??:??")
            task = t.get("task","").strip()

            html += f'''
            <div class="task-item p-6 rounded-2xl border-l-6 {color} transition-all hover:shadow-xl"
                 data-datetime="{date}T{time}:00" data-task="{task}">
                <div class="flex justify-between items-center">
                    <span class="text-2xl font-bold w-28">{time}</span>
                    <span class="text-xl font-medium flex-1">{task}</span>
                    <span class="px-5 py-2 rounded-full text-white font-bold text-sm {"bg-red-600" if p=="High" else "bg-yellow-600" if p=="Medium" else "bg-green-600"}">
                        {p}
                    </span>
                </div>
            </div>'''
        html += "</div></div>"
    return html + "</div>"

@app.route("/", methods=["GET"])
def home():
    q = unquote(request.args.get("q", "")).strip()
    plan, start, end, _ = create_plan(q) if q else (None, "", "", None)
    calendar = render(plan, start, end) if plan else None

    return render_template_string('''
<!DOCTYPE html><html lang="uk"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DayPilot AI 2025</title><script src="https://cdn.tailwindcss.com"></script>
<style>body{background:linear-gradient(135deg,#667eea,#764ba2);min-height:100vh;font-family:system-ui}
.card{background:rgba(255,255,255,.97);border-radius:2.5rem;box-shadow:0 25px 50px rgba(0,0,.2);backdrop-filter:blur(12px)}
.glow{animation:g 1s infinite alternate;box-shadow:0 0 40px #f59e0b !important}
@keyframes g{from{box-shadow:0 0 20px #f59e0b}to{box-shadow:0 0 50px #f97316}}</style></head>
<body class="p-8"><div class="max-w-7xl mx-auto">
<h1 class="text-9xl font-black text-white text-center mb-12 drop-shadow-2xl">DayPilot AI</h1>
<div class="grid lg:grid-cols-2 gap-12">
<div class="card p-12">
<h2 class="text-4xl font-bold mb-10 text-gray-800">Просто напиши свій план</h2>
<form method="get">
<textarea name="q" rows="16" class="w-full p-8 text-xl rounded-3xl border-4 border-purple-300 focus:border-purple-600 resize-none"
placeholder="з 28 числа по 12 число наступного місяця
або: на цей тиждень
або: на грудень">{{ q }}</textarea>
<button type="submit" class="mt-8 w-full bg-gradient-to-r from-purple-600 to-pink-600 text-white font-black text-5xl py-10 rounded-3xl shadow-2xl hover:scale-105 transition">
    Створити план
</button>
</form>
<div id="status" class="mt-8 p-6 bg-green-100 text-green-800 rounded-2xl text-center font-bold text-2xl">
    Сповіщення: за 15 • 5 • 1 хв
</div>
</div>
<div class="card p-12">
<h2 class="text-4xl font-bold mb-10 text-gray-800">Твій розклад</h2>
{{ calendar|safe if calendar else '<div class="text-center py-60 text-gray-600"><p class="text-7xl font-black mb-10">Готовий!</p><p class="text-4xl">Пиши що хочеш — я все зроблю сам</p></div>' }}
</div></div></div>

<script>
function play(){new Audio("https://assets.mixkit.co/sfx/preview/mixkit-alarm-digital-clock-beep-989.mp3").play().catch(()=>{})}
function go(){
    document.querySelectorAll('.task-item').forEach(el=>{
        const dt=new Date(el.dataset.datetime);
        if(isNaN(dt))return;
        const task=el.dataset.task;
        [15,5,1].forEach(m=>{
            const d=dt-new Date()-m*60*1000;
            if(d>0)setTimeout(()=>{play();el.classList.add('glow');el.scrollIntoView({behavior:"smooth"});
                document.getElementById('status').innerHTML=`ЗА ${m} ХВ: ${task}`;
                if(Notification.permission==="granted")new Notification("DayPilot",{body:`За ${m} хв: ${task}`});
            },d);
        });
    });
}
window.addEventListener('load',()=>{setTimeout(go,1500);
    if("Notification"in window&&Notification.permission==="default")Notification.requestPermission();
});
</script>
</body></html>
''', q=q, calendar=calendar)

if __name__ == "__main__":
    print("DayPilot AI 2025 — ОСТАННЯ ВЕРСІЯ запущено!")
    app.run(host="0.0.0.0", port=5000, debug=False)