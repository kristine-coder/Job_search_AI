**AI Job Search Agent**

სისტემის სრული დოკუმენტაცია

ვერსია 1.0 | 2025

| **სტატუსი:** | Draft - განხილვის ეტაპი |
| ------------ | ----------------------- |
| **ენა:**     | Python 3.10+            |
| **API:**     | Anthropic Claude API    |

# 1\. პროექტის მიმოხილვა

AI Job Search Agent არის ავტომატური სისტემა, რომელიც მომხმარებლის CV-ს და პრეფერენციების საფუძველზე დამოუკიდებლად ეძებს შესაბამის ვაკანსიებს, ფილტრავს მათ, ადაპტირებს განაცხადს და **მომხმარებლის გადახედვისა და ცალსახა დადასტურების შემდეგ** გზავნის მასალას დამსაქმებელთან / არჩეული არხით (იხ. 1.3).

## 1.1. ძირითადი მიზნები

- დაზოგოს მომხმარებლის დრო ვაკანსიების ძიებასა და დაფილტვრაზე
- ავტომატურად მოარგოს CV კონკრეტული ვაკანსიის მოთხოვნებს
- შეინახოს ისტორია ყველა გაგზავნილი განაცხადის
- გააგზავნოს ანგარიში მომხმარებელს ყოველ სეანსზე

## 1.2. რა არ არის ეს სისტემა

**მნიშვნელოვანი შეზღუდვა**

სისტემა ვერ ჩაანაცვლებს ადამიანის განსჯას. **არაფერი უნდა გაიგზავნოს დამსაქმებელთან / გარე სისტემაში მანამ, სანამ მომხმარებელი არ დაადასტურებს გაგზავნას** — წინასწარ უნდა ნახოს რა მიდის: მინიმუმ ადაპტირებული CV, სურვილისამებრ cover letter, ვაკანსიის ბმული/როლი და გაგზავნის არხი (ელფოსტა, ფორმა და ა.შ.). ეს წესი პროექტის ნაგულისხმევი მოლოდინია (პირადი გამოყენება); ტექნიკურად „სრული ავტომატიზაცია“ დოკუმენტირებულია ფაზებად, მაგრამ გაგზავნა ყოველთვის უნდა იყოს გამჭვირვალე და მომხმარებლის კონტროლქვეშ.

## 1.3. გაგზავნამდე დათვალიერება (სავალდებულო პრინციპი)

- **Default:** გაგზავნის ყოველი ნაბიჯი — პრევიუ + დადასტურება (semi-auto ან ტოლაში იგივე human-in-the-loop).
- **რას გულისხმობს „ვნახო“:** ფინალური ტექსტ(ებ)ი, ვისთვის / სად მიდის, რომელ ვაკანსიაზეა მიბმული.
- **რატომ:** AI შეიძლება დაამზადოს შინაარსი ფაქტობრივი ან ტონის შეცდომებით; გაგზავნა მხოლოდ დადასტურების შემდეგ ამცირებს რეპუტაციულ და სამართლებრივ რისკებს.

# 2\. სისტემის არქიტექტურა

## 2.1. კომპონენტების სქემა

სისტემა შედგება 5 ძირითადი ფენისგან:

| **ფენა**      | **კომპონენტი**              | **პასუხისმგებლობა**                        |
| ------------- | --------------------------- | ------------------------------------------ |
| Input Layer   | CLI / Scheduler / API       | მომხმარებლის ბრძანებები                    |
| Orchestration | Claude Orchestrator         | გადაწყვეტილებების მიღება, plan-and-execute |
| Tools Layer   | Search, Filter, Write, Send | კონკრეტული მოქმედებები                     |
| Data Layer    | SQLite / JSON store         | ლოგები, CV-ები, კანდიდატური ისტორია        |
| Output Layer  | Email / Dashboard / Slack   | შედეგების რეპორტინგი                       |

## 2.2. Agent-ის მუშაობის ციკლი

- მომხმარებელი გადასცემს: CV ტექსტი, სასურველი პოზიცია, ლოკაცია, სალარო
- Orchestrator (Claude) ქმნის plan - რომელი ხელსაწყოები გამოიყენება და რა თანმიმდევრობით
- Search Tool - LinkedIn/Indeed/Glassdoor-ზე ეძებს N ვაკანსიას
- Scoring Tool - ადარებს ვაკანსიას CV-სთან, ანიჭებს ქულას 0-100
- Filter Tool - ტოვებს threshold-ზე მაღლა მყოფ ვაკანსიებს (default: 70+)
- CV Tailoring Tool - ადაპტირებს CV-ს ყოველი ვაკანსიისთვის ცალ-ცალკე
- Cover Letter Tool - წერს cover letter-ს (სურვილისამებრ)
- Apply Tool - გზავნის განაცხადს (ნებართვის შემდეგ)
- Logger - ინახავს ყველაფერს: თარიღი, კომპანია, პოზიცია, სტატუსი
- Reporter - ეგზავნება ანგარიში მომხმარებელს

# 3\. ტექნიკური სტეკი

## 3.1. ძირითადი ბიბლიოთეკები

| **ბიბლიოთეკა**   | **ვერსია** | **გამოყენება**                          |
| ---------------- | ---------- | --------------------------------------- |
| anthropic        | \>=0.25.0  | Claude API - Orchestrator-ი             |
| playwright       | \>=1.40    | LinkedIn / კომპანიის გვერდების scraping |
| serpapi          | \>=0.1.0   | Google Jobs API (ვაკანსიების ძიება)     |
| pydantic         | \>=2.0     | Data validation - ვაკანსიების schema    |
| apscheduler      | \>=3.10    | Cron job - ყოველდღიური გაშვება          |
| smtplib (stdlib) | built-in   | Email გაგზავნა CV-სთან ერთად            |
| sqlite3 (stdlib) | built-in   | ლოკალური DB - ისტორია                   |

## 3.2. Python გარემოს მოთხოვნები

Python >= 3.10

\# requirements.txt

anthropic>=0.25.0

playwright>=1.40.0

serpapi>=0.1.0

pydantic>=2.0.0

apscheduler>=3.10.0

python-dotenv>=1.0.0

jinja2>=3.0.0 # CV/Cover letter templates

# 4\. პროექტის სტრუქტურა

job-agent/

├── main.py # Entry point

├── agent/

│ ├── orchestrator.py # Claude Orchestrator

│ ├── tools/

│ │ ├── search.py # ვაკანსიების ძიება

│ │ ├── scoring.py # CV vs ვაკანსია შეფასება

│ │ ├── cv_tailor.py # CV ადაპტაცია

│ │ ├── cover_letter.py # Cover letter გენერაცია

│ │ └── apply.py # განაცხადის გაგზავნა

├── data/

│ ├── my_cv.txt # ბაზური CV

│ ├── preferences.json # მომხმარებლის პარამეტრები

│ └── applications.db # SQLite ლოგი

├── templates/

│ ├── cv_template.jinja2 # CV შაბლონი

│ └── cover_letter.jinja2 # Cover letter შაბლონი

├── scheduler.py # Cron job კონფიგ

├── reporter.py # Email ანგარიში

└── .env # API გასაღებები (git-ში არ ინახება)

# 5\. კონფიგურაცია

## 5.1. preferences.json - მომხმარებლის პარამეტრები

{

"job_titles": \["Python Developer", "Backend Engineer", "Data Engineer"\],

"locations": \["Tbilisi", "Remote"\],

"salary_min": 2000,

"salary_currency": "USD",

"industries": \["Fintech", "SaaS", "Startup"\],

"blacklist_companies": \["CompanyX", "CompanyY"\],

"match_threshold": 70,

"max_applications_per_day": 10,

"auto_send": false,

"notify_email": "<your@email.com>",

"languages": \["English", "Georgian"\]

}

## 5.2. .env - API გასაღებები

ANTHROPIC_API_KEY=sk-ant-...

SERPAPI_KEY=...

SMTP_HOST=smtp.gmail.com

SMTP_PORT=587

SMTP_USER=<your@gmail.com>

SMTP_PASS=app-specific-password

**უსაფრთხოება**

.env ფაილი არასოდეს ხვდება git-ში. დამატეთ .gitignore-ში: echo '.env' >> .gitignore

# 6\. ხელსაწყოების სპეციფიკაცია (Tools API)

Claude-ს გადაეცემა შემდეგი tools, რომლებითაც ის დამოუკიდებლად განსაზღვრავს რომელი გამოიყენოს:

## 6.1. search_jobs

| **პარამეტრი** | **ტიპი** | **აღწერა**                               |
| ------------- | -------- | ---------------------------------------- |
| query         | string   | ძიების ტექსტი - "Python Backend Tbilisi" |
| location      | string   | ქალაქი ან "Remote"                       |
| salary_min    | number   | მინიმალური სალარო USD-ში                 |
| max_results   | number   | მაქსიმალური შედეგი (default: 20)         |

## 6.2. score_match

| **პარამეტრი**   | **ტიპი** | **აღწერა**                                          |
| --------------- | -------- | --------------------------------------------------- |
| cv_text         | string   | მომხმარებლის CV სრული ტექსტი                        |
| job_description | string   | ვაკანსიის სრული აღწერა                              |
| returns         | object   | {score: 0-100, reasons: \[\], missing_skills: \[\]} |

## 6.3. tailor_cv

| **პარამეტრი**   | **ტიპი** | **აღწერა**                           |
| --------------- | -------- | ------------------------------------ |
| base_cv         | string   | ორიგინალი CV                         |
| job_description | string   | ვაკანსიის მოთხოვნები                 |
| tone            | string   | "formal" \| "startup" \| "technical" |
| returns         | string   | ადაპტირებული CV ტექსტი               |

## 6.4. send_application

| **პარამეტრი** | **ტიპი** | **აღწერა**                   |
| ------------- | -------- | ---------------------------- |
| job_url       | string   | ვაკანსიის URL                |
| tailored_cv   | string   | ადაპტირებული CV              |
| cover_letter  | string   | Cover letter (სურვილისამებრ) |
| method        | string   | "email" \| "form" \| "api"   |

# 7\. მუშაობის რეჟიმები

## 7.1. Manual (ხელით გაშვება)

საუკეთესოა სათავეში. გაუშვი ბრძანებით, ნახე შედეგი, მიიღე გადაწყვეტილება:

python main.py --mode manual --title 'Python Developer' --location 'Tbilisi'

## 7.2. Semi-Automated (რეკომენდებული)

AI ეძებს და ფილტრავს, მომხმარებელი ამტკიცებს გაგზავნამდე. Telegram ბოტი ან email approval:

python main.py --mode semi-auto

\# -> გამოგიგზავნის: '5 ვაკანსია მოიძებნა. გაგზავნო? \[Y/N\]'

## 7.3. Full-Auto (Scheduled)

Cron job - ყოველ დილას 8:00-ზე ეძებს, ფილტრავს და გზავნის ლიმიტამდე:

\# scheduler.py - გაუშვი background-ში:

python scheduler.py

\# Cron: ყოველ დილა 8:00-ზე, max 5 განაცხადი

**შენიშვნა (იხ. 1.3):** ნაგულისხმევი პრინციპით გარეთ გაგზავნა **არ ხდება** დადასტურების გარეშე. Full-Auto შეიძლება გამოყენებული იყოს როგორც **ავტომატური ძიება/დრაფტების მომზადება + შენთვის შეტყობინება დასადასტურებლად**, ან როგორც ტექნიკური რეჟიმი მხოლოდ ცალკე, განზრახ opt-in-ით — პირადი გამოყენებისთვის უპირატესია პირველი ვარიანტი.

**გაფრთხილება**

Full-auto რეჟიმში დარწმუნდი, რომ max_applications_per_day პარამეტრი გაქვს დაწესებული. ზედმეტი განაცხადები კომპანიებს ართმევს სურვილს.

# 8\. მონაცემთა ბაზა

## 8.1. Applications ცხრილი (SQLite)

CREATE TABLE applications (

id INTEGER PRIMARY KEY AUTOINCREMENT,

applied_at DATETIME DEFAULT CURRENT_TIMESTAMP,

company TEXT NOT NULL,

title TEXT NOT NULL,

job_url TEXT,

match_score INTEGER,

status TEXT DEFAULT 'sent',

\-- status: sent | viewed | interview | rejected | offer

cv_version TEXT,

notes TEXT

);

## 8.2. სტატუსების ნაკადი

- sent - CV გაგზავნილია
- viewed - კომპანიამ გახსნა (თუ tracking გაქვს)
- interview - გასაუბრებაზე მოგიწვიეს
- rejected - უარი
- offer - შეთავაზება მოიღე

# 9\. შეცდომების მართვა

| **სცენარი**        | **სისტემის რეაქცია**                | **ლოგი**              |
| ------------------ | ----------------------------------- | --------------------- |
| API rate limit     | Exponential backoff - 1s, 2s, 4s... | WARNING + retry count |
| ვაკანსია წაშლილია  | Skip + log, გააგრძელე შემდეგზე      | INFO: skipped         |
| Email bounce       | Save to failed_sends.log            | ERROR + email addr    |
| CV 0% match        | Skip ავტომატურად                    | DEBUG: low_score      |
| Playwright timeout | Retry x3, შემდეგ skip               | WARNING + url         |
| Claude API error   | Stop session + notify user          | ERROR + traceback     |

# 10\. განვითარების გეგმა

## ფაზა 1 - MVP (1-2 კვირა)

- SerpAPI Google Jobs ინტეგრაცია
- Claude tools API - search + score + tailor
- SQLite ლოგი
- Email გაგზავნა (manual approve)

## ფაზა 2 - ავტომატიზაცია (3-4 კვირა)

- APScheduler - ყოველდღიური გაშვება
- Playwright - LinkedIn scraping
- Cover letter გენერაცია
- Email ანგარიში დღის ბოლოს

## ფაზა 3 - გაფართოება (2+ თვე)

- Telegram Bot - approve/reject მობილურიდან
- Dashboard - Flask web UI სტატუსების სანახავად
- Multi-agent - LangGraph პარალელური ძიება
- Interview tracker - კალენდარი, შეხსენებები

# 11\. ეთიკა და საუკეთესო პრაქტიკა

**პრინციპი #1: ხარისხი რაოდენობაზე მეტია**

20 კარგი, ადაპტირებული განაცხადი > 200 ზოგადი. დაბალი match_threshold (50-ზე დაბლა) ამცირებს CV-ს ღირებულებას.

**პრინციპი #2: პატივი ეცი robots.txt-ს**

LinkedIn-ს აკრძალული აქვს scraping. გამოიყენე LinkedIn Jobs API (ფასიანია) ან SerpAPI. Playwright - მხოლოდ კომპანიების კარიერის გვერდებისთვის.

**პრინციპი #3: ყოველთვის გადახედე გაგზავნამდე**

AI ადაპტირებული CV-ს შეიძლება ჰქონდეს ფაქტობრივი შეცდომა. ჩართე human-in-the-loop ნებისმიერ მნიშვნელოვან განაცხადში.