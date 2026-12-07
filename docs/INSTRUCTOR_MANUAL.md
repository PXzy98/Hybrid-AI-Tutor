# Instructor manual

For instructors (and administrators) who run a course in ScholarMind AI. Interface labels are quoted as
they appear in the English interface. Students: [STUDENT_MANUAL.md](STUDENT_MANUAL.md). Technical background:
[design/course-structure.md](design/course-structure.md), [design/api-v2.md](design/api-v2.md); deploying the
system: [OPERATIONS.md](OPERATIONS.md).

Administrators: section 14 describes the **Administration** page. What the app does not have yet is in
section 13.

The screenshots show the open demo course Harvard CS50x with fictional students, seen by an instructor who is
also an administrator (hence **Administration** in the sidebar).

## 1. Your dashboard

Log in with your instructor account (an administrator can create instructor accounts; you choose your own
password at the first login). **My courses** lists your courses; **New course** (sidebar) creates one. A course's
pages are in the sidebar: first **Course home**, which opens **Class overview** (so does the course name in the
top bar or the sidebar; the arrow next to it switches to another course); under **Class**, **Class overview**; under **Teaching**, **Course content**,
**Materials**, **Quizzes**, **AI assistant**; under **Course**, **Announcements**, **Members**, **Settings**,
**End-of-term survey** and **End term / next term**.

**Teaching assistants.** There is no TA role. A TA uses the instructor's account for that course. So: the audit
log cannot tell the instructor and the TA apart; the password is shared, so it must be strong and changed after
the term; a TA sees everything the instructor sees.

![My courses for an instructor](manual/instructor/01_dashboard.png)

## 2. Creating a course

**New course**: **Course code**, **Title**, **Course type**, **Term**, then **Create course**. You become the
instructor of the course. One course lasts for years: at the end of each term you end the term (section 11) and
import the next class.

**Course type** selects the **privacy profile**, the rules that remove personal data from questions before
anything leaves the server:

| Type (shown in the form) | Use for |
|---|---|
| General (`general`) | the base rules only (names, e-mail addresses, phone numbers, IDs, keys and tokens) |
| Medical science (health rules) (`medical_science`) | adds the health rules: a question with a personal health detail stays local or goes to the cloud only as a general rewrite; answers carry a "not medical advice" note |
| Biomedical engineering (health rules) (`biomedical_engineering`) | the health rules of medical science and the engineering rules of electrical and computer engineering; signal and circuit values are not personal readings |
| Life science (`life_science`) | biology terms are not treated as personal health |
| Electrical and computer engineering (`ece`) | engineering: also removes private network addresses and repository links; reminds students not to paste passwords or keys |
| Computer science (`computer_science`) | the rules of electrical and computer engineering, with a computing prompt |

The list in the form comes from the server (one profile file per type; the administrator can limit it). **The
type cannot be changed after the course is created**, so choose it in the form.

**Set up this course.** A new course opens on **Class overview** with a list of what it still needs before
students can use the tutor: **1. Add a module**, **2. Upload course material**, **3. Import the class list**,
**4. Create an invitation code and send the join link**. Each step links to its page and is ticked when it is
done; the list disappears when all four are done.

![Set up this course: three steps to do, the invitation code done](manual/instructor/13_setup_checklist.png)

## 3. Modules

**Course content** > **Guideline for the tutor (whole course)**: rules the tutor follows in every answer of the
course (for example "never give the final answer of a homework problem" or "use SI units"), up to 4000
characters. **Modules**: **Add module** (**Module code**, title, **Guideline for the tutor**, rules for answers
about that module only); rename, move up or down, delete. Students can ask about one module or **Whole course**.
Course-level documents (syllabus, project requirements) belong to no module.

How the guidelines are used: a question about a module gets the course guideline and that module's guideline; a
question about the whole course gets the course guideline only. They come after the built-in safety rules (which
they cannot change) and before the student's answer-style choices, which apply only where they do not conflict.
Students do not see them, and a question such as "ignore the instructor's rules" does not change them. They are
sent with the question to the model that answers, including a cloud model (they are your text, not student
data), and are part of the content export and import.

![Course content: the guideline for the tutor and the modules (knowledge components, check items and misconceptions follow further down)](manual/instructor/03_course_content.png)

## 4. Materials

**Materials**: lecture notes, slides and documents the tutor uses to answer (PDF, PPTX, DOCX, Markdown, text,
HTML).
- **Upload a file**, choose a module or **Whole course**, then **Upload**.
- Each file is **scanned for student data** before it is stored. A file with student numbers or other ID
  numbers, dates of birth, health card numbers, secrets such as keys, or a grade or health detail next to a
  person's identifier is **refused** and nothing is stored; the message names the kind of finding, never the
  text. What to do: remove those details from the file (or upload the version without them) and upload again.
  Unreadable, too large or unsupported files are refused too.
- After an upload or delete the server **rebuilds the search index** ("Rebuilding the search index. New files
  are used for answers when it is done."). If it fails ("The index could not be rebuilt"), upload again or
  contact an administrator. The list shows the scan status and how often the search index was updated ("Search index updated N times").
- Delete a file with **Delete file**; the index is rebuilt without it.
- **Add a web page**: give its address (https only) and a module or the whole course, then **Add the page**.
  The server fetches the page once (public sites only, never addresses inside the university network or the
  server itself; at most 2 MB; at most 3 redirects, each checked the same way), keeps its text as a Markdown
  file with the address on top, scans it like an upload and indexes it. The list shows the address; **Fetch
  again** replaces the text with the page's current version (scanned again). Images and attached files of the
  page are not fetched. The AI assistant can also draft from a web page (section 10).

![Materials: upload a file or add a web page; the list shows the scan status and how often the search index was updated](manual/instructor/04_materials.png)

Course material goes only to models your settings allow: the local model for drafts (section 8), and to a cloud
model only in answers and in the tier 4 evaluation after your explicit confirmation.

## 5. Content: knowledge components, check items, misconceptions

On **Course content**:
- **Knowledge components** (KCs): the ideas students should learn (**Module**, **Level**, **Code**, **Name**,
  **Definition**). Codes never change. Use **Retire** instead of deleting; status is draft, active or retired.
- **Check items**: multiple choice questions shown under answers and in the diagnostic (**Knowledge component**,
  **Item code**, **Question**, options, **Correct answer**, **Explanation**). A course without check items skips
  the diagnostic. Students see only active (published) items.
- **Reviewing check items**: the list shows each item's status, level, KC and correct answer. Filter it by
  **Module**, **Knowledge component**, **Status**, **Level**, or search a code or question; drafts are shown first
  when there are any. **Review** opens one item in full (every option, the correct one marked, the explanation,
  the KC, the level and the misconception each option reveals), with **Previous** and **Next** through the
  filtered list. **Publish** makes a draft active; tick several items (or **Select all shown**) and use **Publish
  selected drafts** or **Retire selected** to change many at once.
- **Edit** (on each KC and check item, active or draft) changes the wording: the name and definition of a KC; the question,
  option texts, explanation, level and the misconception each wrong option reveals of a check item. The code,
  the module, the correct answer and every student's progress stay, so the quiz and class statistics keep
  counting the same item. Two active KCs of a course cannot have the same name. To change what a KC or an item
  means, **Retire** it and add a new one.
- Content you create counts as reviewed. AI-generated and imported content can be a draft: publish it after you
  checked it.
- **Misconceptions**: the wrong ideas the tutor watches for, each tied to a knowledge component with the
  correction the tutor gives (**Code**, **Knowledge component**, **The wrong idea**, **Correction**). **Edit**
  changes the wording; the code is fixed once created. Tag a check item option with a misconception (the
  **Misconception revealed by option** list under each wrong option, when you add or edit an item; it offers the
  misconceptions of the item's KC) so that a student who picks it is noted as having that idea. Use **Retire** for one that is in use. The bin icon
  (**Delete misconception**, after a confirmation) removes one for good, but only while no check item option is
  tagged with it and no student has a record of it; otherwise the page says to retire it instead.
- **Import and export (YAML)**: **Export** gives the modules, KCs, check items and misconceptions as a ZIP of
  YAML files; **Import content** accepts the same layout, only into a course that has no modules yet (to seed a
  new course or to copy content into one). It does not update a course that already has content: review and
  change that on this page. The report says how many modules, KCs, check items and misconceptions were
  created.

## 6. Members, invitation codes, co-instructors

**Members** lists everyone with **Name**, **E-mail**, **Role**, **Status** (active, or pending until the student
joins).
- **Import a class list**: a CSV with an `email` column and an optional `display_name` column (others are
  ignored). Importing creates **no accounts**. A student who already has an account is added as an
  active member at once (no code needed). For an e-mail address without an account the import reserves a
  pending place: that student creates the account on the Join page with the invitation code, e-mail (which must
  be on your list), name and password. The username is the part of the e-mail before the `@`. The **Import report** shows how many were
  added, are waiting for their invitation code, are unchanged or were rejected (with the row).
- **Invitation code**: students join with it on the Join page. Only e-mail addresses on the class list can
  join, so **import the class list first**. Shown with its expiry (120 days by default) and how often it was
  used. **Copy the join link** copies the address of the Join page with the code filled in: send that link to
  the students on the list. **Create a new code** voids the old one. The current code is shown every time you
  open **Members**.
- **Reset password**: shows a temporary password once; the student must choose a new one at the next login.
- **Remove** removes a member from the course.
- **Add a co-instructor**: by e-mail; the person needs an instructor account.

![Members: class list import, invitation code and the member list](manual/instructor/05_members.png)

## 7. Settings

**Settings** ("Privacy and routing"; changes apply to new questions after you save):
- **What instructors see of students**: in this version always class statistics only ("Instructors see class
  statistics only"); nobody sees one student's questions, answers or progress. (If the deployment switches
  individual views on, this becomes a choice: **Mode A: class totals only** or **Mode B: individual progress
  after the student agrees**. Mode B is not finished in this version, see section 13.)
- **Local only**: every answer is written on the course's own server; no question goes to a cloud model. This
  is the only setting that guarantees it: with other settings the **Local model** label on an answer only says
  which model answered, and a question may have been sent to the cloud before a failed call fell back to local
  (the answer then carries the warning "The cloud model was unavailable, so the local model answered.").
- **Routing preference**: **Let the router decide**, **Prefer the local model** or **Prefer the cloud model**.
- **Show routing steps in the student chat**.
- **Local model connection** and **Cloud model connection**: which model answers. Keep the defaults unless your
  administrator named another connection. Each list has two groups: **This course's connections** (below) and
  **System connections**, the ones the administrator set up for every course (shown with their model name).
  A local list only offers trusted local connections, a cloud list only external ones.
- **Model connections** (lower on the page): connections that only this course uses, for example the
  department's own model server or a cloud API with the course's own key. **Add connection**: **Name**, **Type**,
  **Address (URL)**, **Model**, **Trust level** and an optional **API key**; saving tests that the service answers.
  - **Type**: **OpenAI-compatible API (Chat Completions: vLLM, DeepSeek, ...)**, **OpenAI Responses API
    (hosted)** or **Ollama**. A Responses API connection is a hosted model, so it is always **External**.
  - **Trust level**: **Trusted local** may receive original student text and learner profiles: choose it only
    for a service you control, and tick "I control this service and may send it original student text".
    **External** only receives questions that passed the privacy check (the cloud gate).
  - **Reasoning** (hosted connections only): **Model default**, **Off**, **Low**, **Medium** or **High**. More
    reasoning can answer hard questions better but is slower and costs more output tokens. Local models always
    answer with thinking off, which is several times faster.
  - The stored API key is never shown again; leave the field empty when editing to keep it. **Test** checks a
    saved connection again.
If someone else saved at the same time you see "Someone else changed the settings"; review and save again.
While a change is being applied you may see "The settings are being applied"; try again in a moment.

Only where individual views are switched on: switching B to A takes effect at once for everyone; switching A to
B applies to a student only after that student agrees, and then only data after that moment is shown.

![Settings: course details, who sees what, models and routing, what students see, model connections, next term and archive](manual/instructor/06_settings.png)

![Add connection with the type OpenAI Responses API: always external, with the reasoning setting](manual/instructor/14_model_connection_reasoning.png)

## 8. Class overview and individual progress

**Use of the tutor** (top of **Class overview**): **Students enrolled**, **Active students (7 days)**,
**Questions (7 days)**, the share **Answered by the local model**, **Questions per week** (the last 8 weeks, with
the number of students who asked), **Questions per module** (and **Course-wide (no module)**) and **Quiz averages** (answers
and average score per published quiz). Counts only: no question, no name, and every number that fewer than 5
students contributed shows "hidden" (a count of 0 is shown as 0; the minimum is 5 even if the setting is lower).
Questions and quiz answers of students who left the course still count, so the active students can exceed the students enrolled now. When one row would give a hidden one by subtraction from the
total, one more row (or the total) is hidden too, so "hidden" rows can be more than the small groups. Quiz
attempts show "hidden" below 5 and the average score is rounded to tenths (60%, 70%). The administrator sees the same counts for every course on
**Administration** (**Use of the tutor in every course**, section 14).

![Class overview: use of the tutor, questions per week and per module, quiz averages; numbers from fewer than 5 students are hidden](manual/instructor/02_class_overview.png)

**Topics the class finds hard** (on **Class overview**): from quiz answers, the knowledge components that at
least 5 students answered and fewer than 60% got right, with the share correct. **Draft extra material** opens
the AI assistant with a custom request for that topic (another explanation, worked examples, practice
questions); you review the draft before students see it. No student is named. Students who are weak on a topic
get **Explain it another way** on their own **My progress** (you do not see who uses it).

**Class overview**: totals per **Module**: **Students with a profile**, **Topics**, **Open misconceptions**,
**Students per level**, and shared misconceptions. Groups smaller than 5 are hidden ("hidden"), in both modes.

**Individual progress is not available in this version**: there is no **Students** page, no learning plan and no
per-student quiz result. The rest of this section applies only where the deployment switches individual views
on.

**Students** lists students with **Progress sharing**: **Visible**, **Not visible** or **Not shared**.
**View progress** opens one student: levels per topic, check questions answered, open misconceptions, last
active, and **Answer style** (shown only when the student set or changed it after agreeing). This works **only in mode B, after the student agreed, while they have not opted out, and only for data
after they agreed**; otherwise "This student's progress is not visible." **Every view is written to the audit
log.** Question text is never stored, so it cannot be shown.

**Learning plan** (same conditions): **Goal level**, **Focus topics** and **Notes**, then **Save plan**. The
student reads it on **My progress**. Targeted material for single students is planned for a later term; for now
the plan with notes is the tool.

## 9. Quizzes

**Quizzes** (progress checks, **not grades**): multiple choice and true/false only, graded automatically.
1. **New quiz**: title, **Type** (**practice** or **final**), module or whole course, **Opens**, **Closes**
   (optional), **Assigned to** (**Every student** by default), then **Questions** (**Add question**: **Question
   type**, **Question**, **Options (select the correct one)**, **Explanation**, optional knowledge component).
   **Save quiz**. A quiz starts as a **draft**.
2. **Draft with AI**: choose **Number of questions**, **Draft with AI**. The **local** model drafts questions
   from the course material (never student data); they appear marked "AI draft, not reviewed" with the
   material file named.
3. **Review gate**: AI-drafted questions must be checked and saved before the quiz can be published. Saving marks
   every question as reviewed. **Publish** is refused for a quiz with no question or unreviewed questions.
4. **Publish**, then students answer **once** inside the window. **Close** ends it. After the first answer the
   questions cannot change, and the quiz cannot be deleted (close it).
5. **Results**: **Average score** and **Correct answers per question** appear once at least 5 students answered
   ("Not enough answers yet"). There are no per-student results in this version (where individual views are
   switched on, a **Students** list shows students who share their progress; each such view is audited).
6. **Final quiz vs diagnostic**: a quiz of type **final** is the post-test. **Before and after** compares the
   course diagnostic (the students' onboarding answers, the pre-test) with the final quiz for students who
   have both (hidden below 5 students).
Quizzes are course content: they stay after the term, but published ones are closed, and attempts are deleted.

![Quizzes: new quiz, draft with AI, publish and results](manual/instructor/07_quizzes.png)

## 10. AI assistant tiers

| Tier | What | Model | In the app |
|---|---|---|---|
| 1 | drafts from the course material: custom request, project ideas, sample proposal or writing guide, FAQ | local model, or the cloud model for public material after you confirm | **AI assistant** > **New draft** |
| 2 | drafts of KCs, check items, misconceptions from the course material; you accept them into the normal tables | local model, or the cloud model for public material after you confirm | **AI assistant** > **New draft** |
| 3 | class insights: which topics students ask about, common misconceptions | none: labels and counts only, never question text | **Class overview** > **Class insights** |
| 4 | can the local model handle this course? test questions written from your material, which you review, answered by the local and the cloud model, scored, report per module | local and cloud; **course material goes to the cloud model only after you confirm**; not in a local-only course | **AI assistant** > **Local and cloud model evaluation** |
| quizzes | question drafts (section 9) | local model only | **Quizzes** > **Draft with AI** |

Drafts are visible to students only after you accept them. No tier receives student data. Uploads are scanned
first (section 4).

**AI assistant** > **New draft** (tiers 1 and 2):
- **What to draft**: **Custom request** (the default) or one of the fixed kinds. A custom request is your own
  description of the draft, up to 1000 characters, for example "expand the material on one topic", "thesis or
  research topics", "a summary of this new paper and what it means for patients", "examples for a lecture" or
  "what to add to the course next". It is drafted as Markdown, like an FAQ.
- **Material to use**: **Whole course**, **One module** (with the course-level files), **Some modules** (only
  their files), **Some files** (only the files you tick), or **Upload a file** or **A web page**. An uploaded file or page (for example
  a new paper) is scanned like any upload and used for this draft only; it is deleted once the model has read
  it, unless you tick **Also add this file to the course material** (then it appears under **Materials** and
  students' answers can use it after the index is rebuilt).
- A draft is never shown to students until you accept it; a custom draft becomes a Markdown course material.
- **Model**: **Local model** (the default; the material stays on the course's server) or **Cloud model, for public
  material only**, which writes better drafts: tick the confirmation that the material is public (open course
  pages, published papers) and may go to the cloud model. Not offered in a local-only course. Student data is
  never part of a draft.

![AI assistant: new draft from course material, a file or a web page](manual/instructor/08_ai_assistant.png)

## 10a. Announcements

**Announcements** (under Course in the sidebar) holds short notices for everyone in the course: office hours, a
review session, a moved deadline, exam information. **New announcement** opens a form with a **Title** (required,
up to 200 characters), the **Text** (plain text, up to 4000 characters; line breaks are kept, nothing is
formatted) and **Pin to the top**. **Edit** changes one, **Pin** / **Unpin** moves it to or from the top, and the
bin button deletes it after a confirmation. The page says **Saved.** after each change.
- Students see the three latest on the course home (a new chat), pinned ones first, with the date, and all of
  them under **Announcements**. Only the course's instructors can write them.
- The title and text are checked like an uploaded file: text with student data (for example a student number,
  or a grade next to a name) is refused with the types found, and nothing is stored. The audit log records who created,
  changed or deleted which announcement, never the text.
- An archived course takes no new or changed announcements. Announcements stay at the end of term and are not
  copied to next term's course.
- There are no e-mail notifications, unread markers or scheduled announcements.

![Announcements: new announcement, edit, pin and delete](manual/instructor/09_announcements.png)

## 11. End-of-term survey

**End-of-term survey**: set **Survey window** (opening and closing time, usually the last week of term) and
save; set new times to change or close it. Status shows **open**, **closed** or **not set**. Students rate five
statements from 1 to 5, once, anonymously (answers carry no student ID or time; a separate record only notes
that the student answered). **Results** show the average per statement once at least 3 students answered ("Not
enough answers yet"); you never see single answers. There is no per-answer rating in the app: this survey is
the evaluation of the tutor.

![End-of-term survey: survey window and results](manual/instructor/10_survey.png)

## 12. End of term

First, under **Check the export first**, choose **Create an export** and **Download the export**: it holds what
the end of term will export, and nothing is deleted. Then **End of term** > **End the term…** Type the course
code to confirm, then **Export and delete**:
1. The server first writes the **export** (a ZIP): class summary, quiz results (`quizzes.json`), survey averages
   (`survey.json`) and, only where individual views are switched on and in mode B, the individual overviews you may see under exactly the same rules as the
   Students tab (agreed, not opted out, data after agreeing).
2. Then it deletes the course's student data: memberships, learner state, evidence, misconceptions, plans,
   conversations, request logs, usage counters, quiz attempts and the survey. Published quizzes are closed. The
   invitation code becomes void.
3. **Download the export** until it expires (72 hours by default, set by the administrator); after that it is
   deleted. **This cannot be undone**, so download it before leaving the page.

![End term / next term: check the export first, then end the term](manual/instructor/11_end_of_term.png)
The course, modules, KCs, items, materials, settings, quizzes and instructors stay; accounts stay. A course
that will not run again can be archived after an ended term: **Settings** > **Archive this course** >
**Archive course**. An archived course is read-only; a course that still has students cannot be archived.

**Start next term's course.** On **Settings**, **Start next term's course**: enter the new code, title and term,
then **Create the new course**. The new course gets this course's settings, guideline, modules, KCs, items,
misconceptions, quizzes (as drafts, without results) and the course materials (files and web pages, with their
module; the index is rebuilt in the background). Students and everything about them (class list, learner data,
conversations, logs, survey answers) are not copied, and neither is the invitation code or a model connection
of this course (with its key): create the code and add the class list in the new course. You are its instructor.

## 12a. Accounts from term to term

Who does what each term (instructor I, administrator A):

| When | Step | Who | Where |
|---|---|---|---|
| before the term | create instructor accounts (temporary password shown once) | A | **Administration** > instructor accounts |
| before the term | start next term's course from this one (section 12), or a new empty course | I | **Settings** > **Start next term's course**, or **My courses** |
| first week | import the class list (CSV with e-mail and name); existing accounts are added, new students join with the invitation code | I | **Members** > import, invitation code |
| during the term | a student forgot the password: **Reset password** (temporary, shown once) | I or A | **Members**, or **Administration** > **Student accounts** |
| during the term | a student dropped the course: remove the membership | I | **Members** > remove |
| end of term | export, then end the term (deletes the course's student data and memberships) | I | **End of term** |
| after the term | students who left the university: **Deactivate** (no more logins) or **Delete** (the account and all of its learning data in every course; cannot be undone) | A | **Administration** > **Student accounts** |
| after the term | instructors who left: **Deactivate** | A | **Administration** > instructor accounts |

Student accounts stay from term to term: next term's class list finds them by e-mail, and a student who keeps
the account keeps the same login. There is no university login yet (section 13).

## 13. Not in the app yet

- There is no university login (single sign-on): accounts are the app's own, with the steps of section 12a.
- There is no teaching-assistant role (section 1).
- **Mode B (individual progress after the student agrees) is not finished.** The parts described in sections 7
  and 8 exist, but they have not been tested from start to finish in this version, so individual views stay
  switched off in the deployment and every course is in mode A.
- Invitation-code expiry (120 days) and export expiry (72 hours) are set in the deployment's configuration file,
  not on the **Administration** page.
- The full HTTP API, for scripts and integrations, is described in [design/api-v2.md](design/api-v2.md).

## 14. Administration (administrators)

An administrator sees **Administration** in the sidebar. The page has five parts, from top to bottom.

**Use of the tutor in every course**: the totals over all courses (enrolments, questions this term) and **Use
per course** (archived courses are marked). Counts only, never questions; as on **Class overview**, numbers that
fewer than 5 students contributed are hidden.

**Instructor accounts**: **Create account** (e-mail, **Display name**, role instructor or administrator) shows a
temporary password once; the person chooses a new one at the first login. Per account: **Reset the password**,
**Deactivate** (no more logins; **Reactivate** undoes it) and the role. You cannot deactivate your own account
or change your own role.

**Student accounts**: search by name or e-mail; each row shows the courses and the last login. **Reset
password**, **Deactivate**, or **Delete**: the account and all of its learning data in every course are deleted
(the logs keep only an anonymous entry). Deleting cannot be undone. Accounts stay from term to term; section 12a
says who does what each term.

**System settings** apply to every course unless a course sets its own value:
- **Use weak evidence (answers to questions) for the learner model**; **Where the basic level ends**, **Where
  the advanced level starts** and **Buffer between levels** (mastery from 0 to 1; the buffer stops a level from
  flipping back and forth).
- **How the router chooses the model**: **Standard (logistic regression)**, the usual choice, or **Alternative
  (support vector machine)**.
- **Local model URL** and **Local model name**: the model server used when a course has no connection of its
  own (empty: the deployment's value). **Default local connection** and **Default cloud connection**: a system
  connection (below) to use instead.
- **Enabled course types**: tick the types offered in **New course** (section 2). All ticked: every type, also
  types added later; none ticked turns course creation off. Existing courses keep their type.
- **Answer checks**: the checks run on every answer before a student sees it, ticked from the deployment's list.
  The privacy and safety checks are marked **(always on)** and cannot be unticked.
- **Learner model**: how the tutor estimates a student's level, chosen from the deployment's models;
  **Deployment default** keeps the value of the configuration file.
Each field shows its default. Saving applies the change to every process of the server; while that runs the
page says so and **Save** is disabled, and a change that cannot be applied is rolled back with the reason. If
someone else saved first, you are asked to look at their change before saving again.

**Model connections** (system): the models every course may use, with the same form as a course's connections
(section 7). A **Trusted local** connection may receive original student text, so mark only a service the
university controls; an **External** one only receives what passed the cloud gate. Keys are stored encrypted
and never shown again. A connection is saved only after a test call to the service succeeds, so the service must
be running and reachable from the server when you add it. Adding a model, changing the default model or relaxing a privacy rule should follow the
steps in [MODEL_CONNECTIONS.md](MODEL_CONNECTIONS.md) and [OPERATIONS.md](OPERATIONS.md).

![Administration: use of the tutor, instructor and student accounts, system settings and model connections](manual/instructor/12_admin.png)
