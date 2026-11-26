// API client — wraps all HTTP calls to the FastAPI backend.
// Every function here corresponds directly to one backend/routers/*.py endpoint.

import axios from "axios";

const API_BASE_URL = "http://localhost:8000";

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

// --- Auth token handling ---
// The JWT returned by /auth/login is stored in localStorage and attached to
// every request via the interceptor below. If the backend ever rejects it
// (expired, revoked, deleted account), the response interceptor clears the
// token and notifies the app so it can fall back to the login screen.

const TOKEN_STORAGE_KEY = "jobmatch_token";
const UNAUTHORIZED_EVENT = "jobmatch:unauthorized";

export function getToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setToken(token) {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

// Request interceptor — attach the bearer token to every outgoing call.
apiClient.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response interceptor — a 401 means the token is no longer valid, so drop
// it and let the app know it needs to show the login screen again.
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      clearToken();
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
    return Promise.reject(error);
  }
);

export { UNAUTHORIZED_EVENT };

// --- Session management ---
// A session_id ties together chat memory (agent/memory.py) so the
// conversation continues across requests. Note this is *conversation*
// scope, not *identity* scope — your identity (and your stored resume)
// comes from the JWT, not from this id.

const SESSION_STORAGE_KEY = "jobmatch_session_id";

export function getSessionId() {
  let sessionId = localStorage.getItem(SESSION_STORAGE_KEY);

  if (!sessionId) {
    sessionId = crypto.randomUUID();
    localStorage.setItem(SESSION_STORAGE_KEY, sessionId);
  }

  return sessionId;
}

export function resetSession() {
  const newSessionId = crypto.randomUUID();
  localStorage.setItem(SESSION_STORAGE_KEY, newSessionId);
  return newSessionId;
}

// --- POST /auth/signup ---

export async function signup({ email, password, fullName }) {
  const response = await apiClient.post("/auth/signup", {
    email,
    password,
    full_name: fullName || null,
  });
  return response.data;
  // Shape: { access_token, token_type, expires_in, user: {...} }
}

// --- POST /auth/login ---

export async function login({ email, password }) {
  const response = await apiClient.post("/auth/login", { email, password });
  return response.data;
  // Shape: { access_token, token_type, expires_in, user: {...} }
}

// --- GET /auth/me ---

export async function getCurrentUser() {
  const response = await apiClient.get("/auth/me");
  return response.data;
  // Shape: { id, email, full_name, created_at, has_resume }
}

// --- POST /chat ---

export async function sendChatMessage(message) {
  const response = await apiClient.post("/chat/", {
    message,
    session_id: getSessionId(),
  });
  return response.data.reply;
}

// --- POST /resume/upload ---

export async function uploadResume(file) {
  const formData = new FormData();
  formData.append("session_id", getSessionId());
  formData.append("file", file);

  const response = await apiClient.post("/resume/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });

  return response.data;
  // Shape: { session_id, filename, skills, years_experience,
  //          job_titles, seniority_level, education, uploaded_at }
}

// --- GET /resume/me ---

export async function getMyResume() {
  const response = await apiClient.get("/resume/me");
  return response.data;
  // Shape: { filename, skills, years_experience, job_titles,
  //          seniority_level, education, uploaded_at }
}

// --- DELETE /resume/me ---

export async function deleteMyResume() {
  await apiClient.delete("/resume/me");
}

// --- POST /jobs/search ---

export async function searchJobs(query, topN = 10) {
  const response = await apiClient.post("/jobs/search", {
    query,
    top_n: topN,
  });
  return response.data;
  // Shape: { query, results: [{ job_id, title, company, location, url,
  //          match_score, snippet }, ...], personalized }
}

// --- POST /jobs/fit-check ---

export async function checkJobFit({ jobId, jobTitle, jobCompany, jobDescription }) {
  const response = await apiClient.post("/jobs/fit-check", {
    session_id: getSessionId(),
    job_id: jobId,
    job_title: jobTitle,
    job_company: jobCompany,
    job_description: jobDescription,
  });
  return response.data;
  // Shape: { fit_score, matching_skills, missing_skills,
  //          seniority_match, summary }
}

export default apiClient;
