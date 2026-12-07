import { askStream } from "./askStream";
import { download, request, resetCsrf, type Schemas, upload } from "./client";

export type Me = Schemas["MeOut"];
export type Course = Schemas["CourseOut"];
export type AdminStudent = Schemas["AdminStudentOut"];
export type Module = Schemas["ModuleOut"];
export type Kc = Schemas["KcOut"];
export type Misconception = Schemas["MisconceptionOut"];
export type MisconceptionBody = Schemas["MisconceptionIn"];
export type MisconceptionPatch = Schemas["MisconceptionPatch"];
export type ImportCounts = Schemas["ImportCountsOut"];
export type Staff = Schemas["StaffOut"];
export type SystemSettings = Schemas["SystemSettingsOut"];
export type SystemValues = Schemas["SystemValues"];
export type ModelEndpoint = Schemas["EndpointOut"];
export type ModelEndpointBody = Schemas["EndpointIn"];
export type ModelEndpointPatch = Schemas["EndpointPatch"];
export type SystemEndpointBrief = Schemas["SystemEndpointBrief"];
export type CheckItemFull = Schemas["ItemOut"];
export type Member = Schemas["MemberOut"];
export type ImportReport = Schemas["ImportReportOut"];
export type Invite = Schemas["InviteOut"];
export type CourseSettings = Schemas["CourseSettingsOut"];
export type CourseValues = Schemas["CourseValues"];
export type AskBody = Schemas["AskIn"];
export type AskResponse = Schemas["AskOut"];
export type Conversation = Schemas["ConversationOut"];
export type ConversationDetail = Schemas["ConversationDetailOut"];
export type CheckItem = Schemas["CheckItemPublic"];
export type CheckResponse = Schemas["CheckResponse"];
export type Onboarding = Schemas["OnboardingOut"];
export type OnboardingBody = Schemas["OnboardingIn"];
export type OnboardingResult = Schemas["CourseOnboardingResult"];
export type CourseProfile = Schemas["CourseProfileOut"];
export type Visibility = Schemas["VisibilityOut"];
export type VisibilityAction = Schemas["VisibilityIn"]["action"];
export type ClassSummary = Schemas["ClassSummary"];
export type StudentOverview = Schemas["InstructorProfileView"];
export type Plan = Schemas["PlanOut"];
export type PlanBody = Schemas["PlanIn"];
export type EndTermResult = Schemas["EndTermOut"];
export type Quiz = Schemas["QuizOut"];
export type StudentQuiz = Schemas["StudentQuizOut"];
export type QuizQuestion = Schemas["QuizQuestion"];
export type QuizResults = Schemas["QuizResults"];
export type OwnAttempt = Schemas["OwnAttempt"];
export type QuizBody = Schemas["QuizIn"];
export type QuizPatch = Schemas["QuizPatch"];
export type DraftBody = Schemas["DraftIn"];
export type Job = Schemas["JobOut"];
export type Survey = Schemas["SurveyOut"];
export type SurveyAnswers = Schemas["SurveyAnswers"];
export type Announcement = Schemas["AnnouncementOut"];
export type AnnouncementBody = Schemas["AnnouncementIn"];
export type AnnouncementPatch = Schemas["AnnouncementPatch"];
export type Materials = Schemas["MaterialsOut"];
export type Material = Schemas["MaterialOut"];
export type AiDraft = Schemas["AiDraftOut"];
export type AiDraftAccept = Schemas["AiDraftAcceptOut"];
export type AiDraftSummary = Schemas["AiDraftSummary"];
export type AiDraftKind = Schemas["AiDraftIn"]["kind"];
export type AiDraftStatus = Schemas["AiDraftSummary"]["status"];
export type Insights = Schemas["InsightsOut"];
export type Evaluation = Schemas["EvaluationOut"];
export type EvaluationSummary = Schemas["EvaluationSummary"];
export type EvaluationQuestion = Schemas["QuestionIn"];
export type Difficulty = Schemas["KcOut"]["difficulty"];

const c = (id: number) => `/courses/${id}`;
const endpoints = (courseId: number | null) => (courseId === null ? "/admin/model-endpoints" : `${c(courseId)}/model-endpoints`);
const body = <T>(value: T) => value;

export const api = {
  // account
  csrf: () => request<Schemas["CsrfOut"]>("GET", "/auth/csrf"),
  login: (username: string, password: string) => request<Me>("POST", "/auth/login", { username, password }),
  logout: async () => {
    await request<void>("POST", "/auth/logout");
    resetCsrf();
  },
  me: () => request<Me>("GET", "/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<Me>("POST", "/auth/change-password", { current_password, new_password }),
  join: (input: Schemas["JoinIn"]) => request<Schemas["JoinOut"]>("POST", "/auth/join", input),

  // courses and content
  courseTypes: () => request<string[]>("GET", "/course-types"),
  courses: () => request<Course[]>("GET", "/courses"),
  createCourse: (input: Schemas["CourseIn"]) => request<Course>("POST", "/courses", input),
  course: (id: number) => request<Course>("GET", c(id)),
  updateCourse: (id: number, changes: Schemas["CoursePatch"]) => request<Course>("PATCH", c(id), changes),
  modules: (id: number) => request<Module[]>("GET", `${c(id)}/modules`),
  createModule: (id: number, input: Schemas["ModuleIn"]) => request<Module>("POST", `${c(id)}/modules`, input),
  updateModule: (id: number, moduleId: number, changes: Schemas["ModulePatch"]) =>
    request<Module>("PATCH", `${c(id)}/modules/${moduleId}`, changes),
  deleteModule: (id: number, moduleId: number) => request<void>("DELETE", `${c(id)}/modules/${moduleId}`),
  reorderModules: (id: number, ids: number[]) => request<Module[]>("POST", `${c(id)}/modules/reorder`, body({ module_ids: ids })),
  kcs: (id: number) => request<Kc[]>("GET", `${c(id)}/kcs`),
  createKc: (id: number, input: Schemas["KcIn"]) => request<Kc>("POST", `${c(id)}/kcs`, input),
  updateKc: (id: number, kcId: number, changes: Schemas["KcPatch"]) => request<Kc>("PATCH", `${c(id)}/kcs/${kcId}`, changes),
  misconceptions: (id: number) => request<Misconception[]>("GET", `${c(id)}/misconceptions`),
  createMisconception: (id: number, input: MisconceptionBody) => request<Misconception>("POST", `${c(id)}/misconceptions`, input),
  updateMisconception: (id: number, mcId: number, changes: MisconceptionPatch) =>
    request<Misconception>("PATCH", `${c(id)}/misconceptions/${mcId}`, changes),
  deleteMisconception: (id: number, mcId: number) => request<void>("DELETE", `${c(id)}/misconceptions/${mcId}`),
  exportContent: (id: number) => download(`${c(id)}/content/export`),
  importContent: (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return upload<ImportCounts>(`${c(id)}/content/import`, form);
  },
  archiveCourse: (id: number) => request<Course>("POST", `${c(id)}/archive`),
  checkItems: (id: number) => request<CheckItemFull[]>("GET", `${c(id)}/check-items`),
  createCheckItem: (id: number, input: Schemas["ItemIn"]) => request<CheckItemFull>("POST", `${c(id)}/check-items`, input),
  updateCheckItem: (id: number, itemId: number, changes: Schemas["ItemPatch"]) =>
    request<CheckItemFull>("PATCH", `${c(id)}/check-items/${itemId}`, changes),

  // members, invitation, settings, end of term
  members: (id: number) => request<Member[]>("GET", `${c(id)}/members`),
  importMembers: (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return upload<ImportReport>(`${c(id)}/members/import`, form);
  },
  addInstructor: (id: number, email: string) => request<Member>("POST", `${c(id)}/members/instructors`, { email }),
  removeMember: (id: number, memberId: number) => request<void>("DELETE", `${c(id)}/members/${memberId}`),
  resetMemberPassword: (id: number, memberId: number) =>
    request<Schemas["TemporaryPasswordOut"]>("POST", `${c(id)}/members/${memberId}/reset-password`),
  invite: (id: number) => request<Invite | null>("GET", `${c(id)}/invite`),
  rotateInvite: (id: number) => request<Schemas["NewInviteOut"]>("POST", `${c(id)}/invite/rotate`),
  courseSettings: (id: number) => request<CourseSettings>("GET", `${c(id)}/settings`),
  saveCourseSettings: (id: number, values: CourseValues, version: number) =>
    request<CourseSettings>("PUT", `${c(id)}/settings`, { values, version }),
  copyCourse: (id: number, input: Schemas["NextTermIn"]) =>
    request<Schemas["NextTermOut"]>("POST", `${c(id)}/copy`, input),
  createExport: (id: number) => request<Schemas["ExportOut"]>("POST", `${c(id)}/exports`),
  endTerm: (id: number) => request<EndTermResult>("POST", `${c(id)}/end-term`, { confirm: true }),
  downloadExport: (id: number, exportId: string) => download(`${c(id)}/exports/${encodeURIComponent(exportId)}`),

  // student learning
  askStream,
  check: (id: number, item_id: string, choice: string) =>
    request<CheckResponse>("POST", `${c(id)}/check`, { item_id, choice }),
  conversations: (id: number) => request<Conversation[]>("GET", `${c(id)}/conversations`),
  conversation: (id: number, conversationId: string, language = "en") =>
    request<ConversationDetail>("GET", `${c(id)}/conversations/${encodeURIComponent(conversationId)}?language=${language}`),
  // the consent text and the preference questions come in the interface language
  onboarding: (id: number, moduleId?: number, language: "en" | "fr" = "en") => {
    const params = new URLSearchParams({ language });
    if (moduleId !== undefined) params.set("module_id", String(moduleId));
    return request<Onboarding>("GET", `${c(id)}/onboarding?${params}`);
  },
  submitOnboarding: (id: number, input: OnboardingBody) => request<OnboardingResult>("POST", `${c(id)}/onboarding`, input),
  profile: (id: number) => request<CourseProfile>("GET", `${c(id)}/me/profile`),
  setVisibility: (id: number, action: VisibilityAction) => request<Visibility>("POST", `${c(id)}/me/visibility`, { action }),

  // instructor views of learners
  classSummary: (id: number, moduleId: number) =>
    request<ClassSummary>("GET", `${c(id)}/class-summary?module_id=${moduleId}`),
  studentOverview: (id: number, studentId: string) =>
    request<StudentOverview>("GET", `${c(id)}/students/${encodeURIComponent(studentId)}/overview`),
  studentPlan: (id: number, studentId: string) => request<Plan>("GET", `${c(id)}/students/${encodeURIComponent(studentId)}/plan`),
  savePlan: (id: number, studentId: string, plan: PlanBody) =>
    request<Plan>("PUT", `${c(id)}/students/${encodeURIComponent(studentId)}/plan`, plan),

  // materials
  materials: (id: number) => request<Materials>("GET", `${c(id)}/materials`),
  uploadMaterial: (id: number, file: File, moduleId: number | null) => {
    const form = new FormData();
    form.append("file", file);
    if (moduleId !== null) form.append("module_id", String(moduleId));
    return upload<Schemas["UploadOut"]>(`${c(id)}/materials`, form);
  },
  deleteMaterial: (id: number, materialId: number) => request<void>("DELETE", `${c(id)}/materials/${materialId}`),
  // V7: a web page as material (fetched by the server under the outbound rules), and fetched again
  addUrlMaterial: (id: number, url: string, moduleId: number | null) =>
    request<Schemas["UploadOut"]>("POST", `${c(id)}/materials/url`, { url, module_id: moduleId }),
  refetchMaterial: (id: number, materialId: number) =>
    request<Schemas["UploadOut"]>("POST", `${c(id)}/materials/${materialId}/refetch`),
  deleteLearningData: (id: number) => request<void>("DELETE", `${c(id)}/me/learning-data`),
  // V15: the student's own answer instruction (global, like the preferences; local model only)
  answerInstruction: () => request<Schemas["InstructionIO"]>("GET", "/me/answer-instruction"),
  saveAnswerInstruction: (text: string) => request<Schemas["InstructionIO"]>("PUT", "/me/answer-instruction", { text }),

  // quizzes
  quizzes: (id: number) => request<Quiz[]>("GET", `${c(id)}/quizzes`),
  studentQuizzes: (id: number) => request<StudentQuiz[]>("GET", `${c(id)}/quizzes`),
  createQuiz: (id: number, input: QuizBody) => request<Quiz>("POST", `${c(id)}/quizzes`, input),
  updateQuiz: (id: number, quizId: number, changes: QuizPatch) => request<Quiz>("PATCH", `${c(id)}/quizzes/${quizId}`, changes),
  deleteQuiz: (id: number, quizId: number) => request<void>("DELETE", `${c(id)}/quizzes/${quizId}`),
  draftQuiz: (id: number, quizId: number, input: DraftBody) =>
    request<Schemas["DraftOut"]>("POST", `${c(id)}/quizzes/${quizId}/drafts`, input),
  job: (id: number, jobId: number) => request<Job>("GET", `${c(id)}/jobs/${jobId}`),
  attemptQuiz: (id: number, quizId: number, answers: number[]) =>
    request<OwnAttempt>("POST", `${c(id)}/quizzes/${quizId}/attempt`, { answers }),
  quizResults: (id: number, quizId: number) => request<QuizResults>("GET", `${c(id)}/quizzes/${quizId}/results`),

  // end-of-term survey
  survey: (id: number) => request<Survey>("GET", `${c(id)}/survey`),
  setSurveyWindow: (id: number, opens_at: string, closes_at: string) =>
    request<Survey>("PUT", `${c(id)}/survey`, { opens_at, closes_at }),
  answerSurvey: (id: number, answers: SurveyAnswers) => request<Survey>("POST", `${c(id)}/survey/responses`, answers),

  // V20: course announcements (every member reads them, pinned first; instructors write them)
  announcements: (id: number) => request<Announcement[]>("GET", `${c(id)}/announcements`),
  createAnnouncement: (id: number, input: AnnouncementBody) => request<Announcement>("POST", `${c(id)}/announcements`, input),
  updateAnnouncement: (id: number, announcementId: number, changes: AnnouncementPatch) =>
    request<Announcement>("PATCH", `${c(id)}/announcements/${announcementId}`, changes),
  deleteAnnouncement: (id: number, announcementId: number) => request<void>("DELETE", `${c(id)}/announcements/${announcementId}`),

  // instructor AI (tiers 1 to 4) and class insights
  aiDrafts: (id: number, status?: AiDraftStatus) =>
    request<AiDraftSummary[]>("GET", `${c(id)}/ai/drafts${status ? `?status=${status}` : ""}`),
  aiDraft: (id: number, draftId: number) => request<AiDraft>("GET", `${c(id)}/ai/drafts/${draftId}`),
  createAiDraft: (id: number, input: Schemas["AiDraftIn"]) => request<AiDraft>("POST", `${c(id)}/ai/drafts`, input),
  // V6: a file uploaded for this draft only, or also added to the course material
  createAiDraftFromUpload: (id: number, input: { file: File; kind: AiDraftKind; request: string; focus: string;
                                                 addToCourse: boolean; moduleId: number | null; cloud?: boolean }) => {
    const form = new FormData();
    form.append("file", input.file);
    form.append("kind", input.kind);
    form.append("request", input.request);
    form.append("focus", input.focus);
    form.append("add_to_course", String(input.addToCourse));
    if (input.moduleId !== null) form.append("module_id", String(input.moduleId));
    if (input.cloud) { form.append("model", "cloud"); form.append("confirm_cloud", "true"); }  // V16, confirmed in the form
    return upload<AiDraft>(`${c(id)}/ai/drafts/upload`, form);
  },
  createAiDraftFromUrl: (id: number, input: Schemas["AiDraftUrlIn"]) => request<AiDraft>("POST", `${c(id)}/ai/drafts/url`, input),
  updateAiDraft: (id: number, draftId: number, content: Record<string, unknown>) =>
    request<AiDraft>("PATCH", `${c(id)}/ai/drafts/${draftId}`, { content }),
  acceptAiDraft: (id: number, draftId: number, moduleId: number | null) =>
    request<Schemas["AiDraftAcceptOut"]>("POST", `${c(id)}/ai/drafts/${draftId}/accept`, moduleId === null ? {} : { module_id: moduleId }),
  discardAiDraft: (id: number, draftId: number) => request<void>("DELETE", `${c(id)}/ai/drafts/${draftId}`),
  insights: (id: number) => request<Insights>("GET", `${c(id)}/insights`),
  courseStatistics: (id: number) => request<Schemas["CourseStatisticsOut"]>("GET", `${c(id)}/statistics`),
  weakTopics: (id: number) => request<Schemas["WeakTopicsOut"]>("GET", `${c(id)}/weak-topics`),
  evaluations: (id: number) => request<EvaluationSummary[]>("GET", `${c(id)}/ai/evaluations`),
  evaluation: (id: number, evalId: number) => request<Evaluation>("GET", `${c(id)}/ai/evaluations/${evalId}`),
  createEvaluation: (id: number, input: Schemas["EvaluationIn"]) => request<Evaluation>("POST", `${c(id)}/ai/evaluations`, input),
  setEvaluationQuestions: (id: number, evalId: number, questions: EvaluationQuestion[]) =>
    request<Evaluation>("PUT", `${c(id)}/ai/evaluations/${evalId}/questions`, { questions }),
  runEvaluation: (id: number, evalId: number, confirm_cloud: boolean) =>
    request<Evaluation>("POST", `${c(id)}/ai/evaluations/${evalId}/run`, { confirm_cloud }),
  spotCheck: (id: number, evalId: number, questionId: number, agrees_with_judge: boolean) =>
    request<Evaluation>("PATCH", `${c(id)}/ai/evaluations/${evalId}/results/${questionId}`, { agrees_with_judge }),

  // system administration (admin only; the server enforces it)
  staff: () => request<Staff[]>("GET", "/admin/instructors"),
  createStaff: (input: Schemas["StaffIn"]) => request<Schemas["NewStaffOut"]>("POST", "/admin/instructors", input),
  updateStaff: (accountId: number, changes: Schemas["StaffPatch"]) => request<Staff>("PATCH", `/admin/instructors/${accountId}`, changes),
  resetStaffPassword: (accountId: number) =>
    request<Schemas["TemporaryPasswordOut"]>("POST", `/admin/instructors/${accountId}/reset-password`),
  // V9: student accounts, kept from term to term
  students: () => request<AdminStudent[]>("GET", "/admin/students"),
  updateStudent: (accountId: number, active: boolean) =>
    request<AdminStudent>("PATCH", `/admin/students/${accountId}`, { active }),
  resetStudentPassword: (accountId: number) =>
    request<Schemas["TemporaryPasswordOut"]>("POST", `/admin/students/${accountId}/reset-password`),
  deleteStudent: (accountId: number) => request<void>("DELETE", `/admin/students/${accountId}`),
  systemSettings: () => request<SystemSettings>("GET", "/admin/settings"),
  systemStatistics: () => request<Schemas["SystemStatisticsOut"]>("GET", "/admin/statistics"),
  applyStatus: () => request<Schemas["ApplyStatusOut"]>("GET", "/admin/settings/apply-status"),
  saveSystemSettings: (values: SystemValues, version: number) => request<SystemSettings>("PUT", "/admin/settings", { values, version }),
  // model connections: system scope (courseId null, admin) or one course (instructors)
  modelEndpoints: (courseId: number | null) => request<ModelEndpoint[]>("GET", endpoints(courseId)),
  systemEndpointsForCourse: (courseId: number) => request<SystemEndpointBrief[]>("GET", `/courses/${courseId}/model-endpoints/system`),
  createModelEndpoint: (courseId: number | null, input: ModelEndpointBody) => request<ModelEndpoint>("POST", endpoints(courseId), input),
  updateModelEndpoint: (courseId: number | null, id: number, changes: ModelEndpointPatch) =>
    request<ModelEndpoint>("PATCH", `${endpoints(courseId)}/${id}`, changes),
  testModelEndpoint: (courseId: number | null, id: number) => request<ModelEndpoint>("POST", `${endpoints(courseId)}/${id}/test`),
  deleteModelEndpoint: (courseId: number | null, id: number) => request<void>("DELETE", `${endpoints(courseId)}/${id}`),
};
