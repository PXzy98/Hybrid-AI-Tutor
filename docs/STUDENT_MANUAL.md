# Student manual

For students of a course that uses ScholarMind AI. Interface labels are quoted as they appear in the
English interface (French is available through the language switch). The instructor manual is
[INSTRUCTOR_MANUAL.md](INSTRUCTOR_MANUAL.md).

The tutor is for learning only. It can make mistakes: check important facts against your course material.

The screenshots show the open demo course Harvard CS50x with a fictional student account; your course looks the
same with its own material. The app also works on a phone: the sidebar becomes a menu button.

When a new version of the app is installed while your page is open, the page reloads itself once the next time
you open another page. What you typed in the question box may be lost then; your conversations are kept.

## 1. Joining a course

1. Get the **invitation code** from your instructor.
2. Open the **Join a course** page (the link "Have an invitation code?" on the login page).
3. New to the system: fill in **Invitation code**, **E-mail address**, **Your name** and **Choose a password**,
   then **Join**. This step creates your account. Your e-mail address must already be on the class list your
   instructor imported: the code alone, or an address of an allowed domain (`uottawa.ca` by default), is not
   enough. The password needs at least 10 characters.
4. Already have an account: if your instructor imported the class list after you had an account, the course
   is already in your list and you need no code. Otherwise log in, use **Join a course** in the sidebar and enter
   only the code.
5. Importing the class list does not create accounts; it only reserves a place for each e-mail address without
   an account until the student joins. If you logged in with a temporary password (after a reset) you must choose your own first
   ("Choose your password").

Your instructor can reset your password; you then get a temporary one and choose a new one at the next login.
Codes expire (120 days by default); ask for a new one if yours does not work.

![The Join a course page: invitation code, e-mail address, name and password](manual/student/02_join.png)

## 2. Choosing a course and a module

**My courses** lists your courses; open one to get the student dashboard. **Course home** (the first item of the
course's pages), or the course name in the top bar or the sidebar, always brings you back to the course's start
page: a new, empty chat. The arrow next to the course name in the sidebar switches to another of your courses.
The sidebar also shows the course's **Modules**: pick one to ask about that module, or **Whole course** to ask
about everything including syllabus and project requirements (the same choice is next to the question box,
section 3). Your earlier chats are listed by date; **New chat** starts a new one.

![My courses: the courses you joined](manual/student/03_course_picker.png)
A conversation belongs to one course. The sidebar has the course's pages: **Course home**, **Chat**,
**Announcements**, **My progress**, **Quizzes**, **Personalize**, **End-of-term survey**.

At the top of every course page a green line says what is private: "Private: only you see your questions,
answers and progress. Your instructor sees class statistics only." **What is private?** opens the full notice
(it is open on your first visit to a course; **Got it** closes it): no one, not even the instructor, sees your
questions, answers or progress; the instructor sees class statistics only; questions are not stored in readable
form and personal details are removed before a question can go to a cloud model (a question about your own health
stays on the course's model, or in some courses only a general version without personal details is sent); on
**My progress** you can see and delete what the tutor learned about you. Where your instructor has switched on
individual views, the notice says instead that your progress stays private unless you agree to share it.

![First visit to a course: the privacy notice is open, with Got it; below it the latest announcements and the question box](manual/student/04_chat_first_visit.png)

## 3. Asking questions (Chat)

- Type in the box ("Type your question…") and press the arrow button (**Send**). Or start from **Suggested
  questions**.
- The list under the box chooses what you ask about: **Whole course** or one module (the same choice as
  **Modules** in the sidebar). If you ask about the whole course and your question names a lecture, week,
  module, chapter or unit with a number ("What does week 3 cover?"), a hint says "This question names a
  lecture. Ask within one module for answers from its material." with a button for each module that may match
  (for example **Week 3: Algorithms**); a button switches to that module. Your question stays in the box; nothing is sent until you press **Send**.
- Ask in **English**: course content and answers are in English for now, and the privacy filter only
  recognizes English.
- "Asking about:" shows the module or the whole course. "Explained at level" shows the level the tutor uses
  for you. If you have not personalized the tutor, "Answers are not adapted to you yet." links to
  **Personalize your tutor**.
- Under an answer you may see **Sources** (the course files and the page or slide the answer is based on),
  a "Check your understanding" question, and "Suggested next:".
- If your instructor switched it on, **Routing steps** shows how the tutor decided where to answer.

![An answer with the Local model label, a note that parts may go beyond the course material, the source file and a suggested next topic](manual/student/05_chat_answer.png)

![Routing steps opened: how the tutor decided where to answer](manual/student/06_chat_routing_steps.png)

![A question on the whole course that names week 3: the hint offers to choose the matching module](manual/student/12_module_hint.png)

On a phone the same answer looks like this:

<img src="manual/student/phone_05_chat_answer.png" alt="The same answer on a phone" width="300">

### Local model or cloud model

Each answer has a label:

| Label | Meaning |
|---|---|
| **Local model** | The answer was written by the course's own model. |
| **Cloud model** | Came from a cloud model. Personal details were removed from the question first. |

The label tells you which model wrote the answer, not whether anything left the server. For example, if the
tutor sent the (privacy-filtered) question to the cloud model and the cloud call failed, the local model
answers instead and the label shows **Local model**; a warning under the answer then says "The cloud model was
unavailable, so the local model answers" (other warnings explain, for example, a privacy check or a local-only
course). Only a course set to **local only** guarantees that no question is sent to a cloud model.

The permanent notice in the chat says: your question goes through a **privacy filter** first; depending on the
question it may be sent to a cloud model with personal details removed. **Do not type personal or health
information.** Questions that contain personal details stay on the local model or are sent only as a general
rewrite without them. An instructor can also make a course **local only**: then no question is ever sent to a
cloud model.

### What is not stored

- The tutor does not store or log your question text in its logs, statistics or learner profile. Your
  instructor can never read what you asked.
- To let you reopen a conversation, the server keeps a sanitized transcript (personal details removed) of your
  own conversations. Only you see it, and it is deleted when you delete your data (section 9) and at the end of
  term.
- The tutor records numbers and labels about what you know (section 4), not words.

## 3a. Announcements

A new chat (the course home) shows the three latest announcements from your instructors, pinned ones first,
with their date. **Announcements** in the sidebar lists all of them. They are read-only; you are not notified by
e-mail, so look at the course home now and then.

![The Announcements page](manual/student/07_announcements.png)

## 4. My progress

**My progress** opens with the **Course summary**: your **Overall level** over the topics assessed so far, the
number of **Open misconceptions**, how many topics are assessed (for example "6 of 7 topics assessed"), and your
**Strongest topics** and **Weakest topics**. Below it, each module lists what the tutor thinks you know, per
topic (knowledge component), in bands: **basic**, **intermediate**, **advanced**, **mastered**, **not assessed**. It also shows "Ideas we are working
on", "A common mix-up:" with "What is true:" for misconceptions the tutor noticed (marked "seen in your
answers" or "may have come up in a question"), and your explanation preferences. You are never graded: the
bands are only there to adapt answers.

![My progress: the course summary, then topics per module with their band and Explain it another way; on the right what your instructor can see, how answers should look and Delete my learning data](manual/student/08_my_progress.png)

A topic in the **basic** band (for example after a quiz) has **Explain it another way**: it opens the chat in
that module with a request for a different explanation, a new example and where to read more, ready for you to
send or change. Where the course allows web search, the answer can also point to outside sources. This stays
between you and the tutor: your instructor only sees class totals.

**How answers should look** (on **My progress**, once you gave consent): tell the tutor in your own words how
to present answers, up to 300 characters, for example "always end with a one-line summary" or "use bullet
points", then **Save**. Your instructor's rules for the course come first: where your request conflicts with
them, the tutor follows the instructor. Only the course's own model reads it; your instructor and cloud models
never see it. Do not write personal details: a text with names, numbers or health details is refused. It is
deleted with your profile when you withdraw consent.

**Personalize** (optional, every part can be skipped, you can change everything later):
1. **Your learning profile**: consent that the tutor keeps a learning profile for you. Without consent your
   answers are not saved and the tutor answers without a profile.
2. **How you like to learn**: example first or idea first, short or detailed answers.
3. **Quick check of what you already know**: one short diagnostic for the whole course, with a few questions
   from every module (at most two per module, twelve in all). Each answer counts for its own module. You take it
   once per course; there is no module to choose.

![Personalize: learning profile consent, how you like to learn and the quick check](manual/student/09_personalize.png)

## 5. What your instructor can see

The course is in one of two modes, shown under **What your instructor can see** on **My progress**, in the
chat banner and during **Personalize**.

| Mode | The instructor sees |
|---|---|
| **A** | Only anonymous class totals, never your own progress. Totals are hidden when fewer than 5 students share them. |
| **B** | Your individual progress and a learning plan, but only after you agree. |

**In this version every course is in mode A**: your instructor only sees class statistics, never your own
progress, questions or answers. Mode B below exists only if the university switches individual views on; it is not finished in this version,
so it stays off.

In mode B:
- **I understand and agree** starts the sharing. The instructor then sees your progress bands, open
  misconceptions, check-question counts, quiz results, your answer style (example or idea first, short or
  detailed) if you set or change it afterwards, and when you were last active, **only from that moment on**
  (older data stays hidden).
- **Stop sharing with my instructor** (opt out): "Your instructor cannot see your progress." The instructor sees
  that you chose not to share, nothing individual, and cannot write a plan for you. Your data still counts in
  the class totals and the tutor still adapts to you.
- **Share again** opts back in; sharing then starts from that moment.
- If the instructor switches the course back to mode A, sharing stops immediately. If it is switched to B again
  you are asked again.
- Every time an instructor opens an individual view it is written to an audit log.

The instructor **cannot** see: what you asked (it is never stored), the answers you were given, your
conversations, your consent text, anything from before you agreed, or anything at all if you
opted out or the mode is A.

## 6. Learning plan

Not available in this version (no instructor sees your progress). In mode B, after you agreed, the instructor
may write a plan: a **Goal level**, **Focus topics** and **Notes**.
You see it under **Learning plan** on **My progress**; it is read-only for you.

## 7. Quizzes

**Quizzes** lists the quizzes your instructor published for you. They are short multiple choice and true/false
questions for checking your progress. **They are not grades.**
- You can answer **once**. Open the quiz while it is open (see Opens/Closes), answer every question and press
  **Submit answers**. The result and the explanations appear right away and stay visible afterwards.
- A closed quiz you did not answer shows nothing.
- If you gave consent, your answers also update your progress bands.
- The instructor sees class totals (once at least 5 students answered) and, only in mode B after you agreed,
  your own score. A **final** quiz is compared with your diagnostic answers ("Before and after").

![Quizzes: the published quizzes of the course](manual/student/10_quizzes.png)

![A quiz: answer every question, then Submit answers](manual/student/11_quiz_attempt.png)

## 8. End-of-term survey

In the survey window your instructor sets, **End-of-term survey** shows five statements about how the tutor
helped you. Rate each from 1 (not at all) to 5 (very much), then **Submit survey**. You answer once.
It is anonymous: your answers are saved without your name, ID or time. A separate record only notes that you
answered, so that nobody answers twice, and it cannot be linked to your ratings. There is no free text. The
instructor sees averages only, and only when at least 3 students answered.

## 9. Deleting my data in a course

On **My progress**, **Delete my learning data in this course** removes your learning profile, progress bands,
answers to check questions and quizzes, and your conversations in this course. Other courses, your account,
preferences and consent stay. It cannot be undone. (Your anonymous survey answer cannot be found again, so it
stays until the end of term.)

## 10. End of term

When the instructor ends the term, the course's student data is exported by the instructor (class totals and,
only for students who share in mode B, the individual progress the instructor may already see) and then
deleted: your membership, profile, evidence, plan, conversations, quiz attempts and survey data. Your account
stays, so you can join next term's course with a new code. Published quizzes are closed.
