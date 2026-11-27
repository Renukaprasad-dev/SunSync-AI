import {
  Machine,
  Tariff,
  SolarProfile,
  OptimizationResponse,
  ForecastResponse,
  Site,
  SiteUpdate,
  HealthResponse,
  SiteConfigPayload,
  SiteConfigResponse,
  OptimizationRunSummary,
  OptimizationRunDetail,
  BillRealityCheckRequest,
  BillRealityCheckResponse,
  UserResponse,
  AuthTokenResponse,
  UserRegisterRequest,
  UserLoginRequest,
  UserSession,
  AnonymousSession,
} from "./types";

const RAW_API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
export const API_BASE_URL = RAW_API_BASE_URL.replace(/\/+$/, "");

export type { AnonymousSession, UserSession, UserResponse, AuthTokenResponse };

const SESSION_STORAGE_KEY = "sunsync_anonymous_session";
const USER_SESSION_STORAGE_KEY = "sunsync_user_session";
let activeSession: AnonymousSession | null = null;
let activeUserSession: UserSession | null = null;
let sessionRequest: Promise<AnonymousSession> | null = null;

export function getStoredUserSession(): UserSession | null {
  if (activeUserSession) {
    if (activeUserSession.expires_at > Math.floor(Date.now() / 1000)) {
      return activeUserSession;
    }
    activeUserSession = null;
  }
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(USER_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw) as UserSession;
    if (session && session.expires_at > Math.floor(Date.now() / 1000)) {
      activeUserSession = session;
      return session;
    }
    window.sessionStorage.removeItem(USER_SESSION_STORAGE_KEY);
  } catch {}
  return null;
}

export function setStoredUserSession(session: UserSession | null): void {
  activeUserSession = session;
  if (typeof window === "undefined") return;
  try {
    if (session) {
      window.sessionStorage.setItem(USER_SESSION_STORAGE_KEY, JSON.stringify(session));
      window.dispatchEvent(new CustomEvent("sunsync-auth-changed", { detail: session }));
    } else {
      window.sessionStorage.removeItem(USER_SESSION_STORAGE_KEY);
      window.dispatchEvent(new CustomEvent("sunsync-auth-changed", { detail: null }));
    }
  } catch {}
}

export function getStoredAnonymousSession(): AnonymousSession | null {
  if (activeSession) return activeSession;
  if (typeof window === "undefined") return null;
  try {
    const rawToken = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (rawToken) {
      const parts = rawToken.split(".");
      if (parts.length === 3) {
        const payload = JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")));
        return {
          access_token: rawToken,
          token_type: "bearer",
          expires_at: payload.exp || 0,
          site_id: payload.site_id || "",
        };
      }
    }
  } catch {}
  return null;
}

async function requestAnonymousSession(existingToken?: string): Promise<AnonymousSession> {
  const headers: HeadersInit = { "Content-Type": "application/json" };
  if (existingToken) (headers as Record<string, string>).Authorization = `Bearer ${existingToken}`;
  const url = `${API_BASE_URL}/auth/session`;
  let response: Response;
  try {
    response = await fetch(url, { method: "POST", headers });
  } catch (error) {
    if (process.env.NODE_ENV !== "production" && API_BASE_URL.includes("localhost:8000")) {
      response = await fetch(url.replace("localhost:8000", "127.0.0.1:8000"), { method: "POST", headers });
    } else {
      throw error;
    }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail || `Anonymous session request failed (${response.status}).`);
  }
  return response.json() as Promise<AnonymousSession>;
}

async function loadOrRenewSession(): Promise<AnonymousSession> {
  let storedToken: string | null = null;
  try { storedToken = window.sessionStorage.getItem(SESSION_STORAGE_KEY); } catch { /* Use memory for this page only. */ }

  let session: AnonymousSession;
  if (storedToken) {
    try {
      session = await requestAnonymousSession(storedToken);
    } catch (error: unknown) {
      const msg = error instanceof Error ? error.message : String(error ?? "");
      if (!msg.includes("401") && !msg.toLowerCase().includes("expired")) throw error;
      session = await requestAnonymousSession();
      try { window.dispatchEvent(new CustomEvent("sunsync-session-restarted")); } catch { /* No browser event target. */ }
    }
  } else {
    session = await requestAnonymousSession();
  }
  activeSession = session;
  try { window.sessionStorage.setItem(SESSION_STORAGE_KEY, session.access_token); } catch { /* Token remains in page memory. */ }
  return session;
}

async function getAnonymousSession(): Promise<AnonymousSession> {
  const userSession = getStoredUserSession();
  if (userSession && userSession.expires_at - Math.floor(Date.now() / 1000) > 60) {
    return {
      access_token: userSession.access_token,
      token_type: "bearer",
      expires_at: userSession.expires_at,
      site_id: userSession.claimed_site_id || "",
    };
  }
  if (activeSession && activeSession.expires_at - Math.floor(Date.now() / 1000) > 180) return activeSession;
  if (!sessionRequest) {
    sessionRequest = loadOrRenewSession().finally(() => { sessionRequest = null; });
  }
  return sessionRequest;
}

async function siteIdOrCurrent(siteId?: string): Promise<string> {
  if (siteId) return siteId;
  const userSession = getStoredUserSession();
  if (userSession && userSession.expires_at - Math.floor(Date.now() / 1000) > 60) {
    if (userSession.claimed_site_id) {
      return userSession.claimed_site_id;
    }
    try {
      const sites = await fetchWithFallback<Array<{ id: string }>>("/sites");
      const owned = sites.find((s) => s.id !== "00000000-0000-0000-0000-000000000001" && s.id !== "demo-site-00000000-0000-0000-0000-000000000001");
      const resolvedId = owned?.id || sites[0]?.id;
      if (resolvedId) {
        userSession.claimed_site_id = resolvedId;
        setStoredUserSession(userSession);
        return resolvedId;
      }
    } catch {
      // Fall through to anonymous session only if user site resolution fails
    }
  }
  return (await getAnonymousSession()).site_id;
}

export async function fetchWithFallback<T>(url: string, options?: RequestInit): Promise<T> {
  const method = (options?.method || "GET").toUpperCase();
  const isGet = method === "GET";
  const maxAttempts = isGet ? 2 : 1;
  const isDev = process.env.NODE_ENV !== "production";

  let lastError: unknown = null;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const primaryUrl = `${API_BASE_URL}${url}`;
      const userSession = getStoredUserSession();
      let token: string;
      if (userSession && userSession.expires_at - Math.floor(Date.now() / 1000) > 60) {
        token = userSession.access_token;
      } else {
        const session = await getAnonymousSession();
        token = session.access_token;
      }
      const headers = new Headers(options?.headers);
      if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
      headers.set("Authorization", `Bearer ${token}`);
      let res: Response;

      try {
        res = await fetch(primaryUrl, {
          ...options,
          headers
        });
      } catch (networkErr: unknown) {
        // Restrict localhost -> 127.0.0.1 client retry:
        // 1. Only in development builds (never production)
        // 2. Only if the connection was genuinely refused before receiving any HTTP response
        if (isDev && API_BASE_URL.includes("localhost:8000")) {
          try {
            const fallbackHostUrl = primaryUrl.replace("localhost:8000", "127.0.0.1:8000");
            res = await fetch(fallbackHostUrl, {
              ...options,
              headers
            });
          } catch {
            throw networkErr;
          }
        } else {
          throw networkErr;
        }
      }

      if (!res.ok) {
        let detail = res.statusText || "Request failed";
        try {
          const errJson = await res.json();
          if (errJson?.detail) {
            detail = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
          }
        } catch {}

        let message: string;
        if (res.status === 400) {
          message = `Bad request (400): ${detail}`;
        } else if (res.status === 401) {
          message = userSession
            ? `Authentication session expired (401): ${detail}. Please log in again.`
            : `Session authorization failed (401): ${detail}. Reload the page to start a new anonymous session.`;
        } else if (res.status === 403) {
          message = `Access forbidden (403): ${detail}`;
        } else if (res.status === 404) {
          message = `Resource not found (404): ${detail}`;
        } else if (res.status === 409) {
          message = `Configuration conflict (409): ${detail}`;
        } else if (res.status === 413) {
          message = `Payload too large (413): ${detail}`;
        } else if (res.status === 422) {
          message = `Validation error (422): ${detail}`;
        } else if (res.status === 429) {
          message = `Rate limit exceeded (429): ${detail}`;
        } else if (res.status === 500) {
          message = `Server error (500): ${detail}`;
        } else if (res.status === 502 || res.status === 503 || res.status === 504) {
          message = `Backend service unavailable (${res.status}): ${detail}`;
        } else {
          message = `Request failed (${res.status}): ${detail}`;
        }

        const error = new Error(message) as Error & { status?: number; detail?: string };
        error.status = res.status;
        error.detail = detail;
        throw error;
      }

      return (await res.json()) as T;
    } catch (err: unknown) {
      lastError = err;
      const isTypeError = err instanceof Error && err.name === "TypeError";
      const errMsg = err instanceof Error ? err.message : String(err ?? "");
      if (isTypeError && (errMsg === "Failed to fetch" || errMsg.includes("fetch"))) {
        const netErr = new Error(
          `Cannot reach the backend at ${API_BASE_URL} (is the FastAPI backend running on port 8000? connection failed or blocked)`
        ) as Error & { status?: number };
        netErr.status = 0;
        lastError = netErr;
      }

      // If GET request, wait briefly and retry
      if (isGet && attempt < maxAttempts) {
        await new Promise((r) => setTimeout(r, 400));
        continue;
      }
      break;
    }
  }

  // Production code must never return mock data on failure
  throw lastError;
}

export async function getHealth(): Promise<HealthResponse> {
  const primaryUrl = `${API_BASE_URL}/health`;
  const isDev = process.env.NODE_ENV !== "production";
  let res: Response;

  try {
    res = await fetch(primaryUrl, {
      method: "GET",
      headers: { "Accept": "application/json" },
      cache: "no-store",
    });
  } catch {
    if (isDev && API_BASE_URL.includes("localhost:8000")) {
      try {
        const fallbackHostUrl = primaryUrl.replace("localhost:8000", "127.0.0.1:8000");
        res = await fetch(fallbackHostUrl, {
          method: "GET",
          headers: { "Accept": "application/json" },
          cache: "no-store",
        });
      } catch {
        throw new Error(
          `Cannot reach the backend at ${API_BASE_URL} (is the FastAPI backend running on port 8000? connection failed)`
        );
      }
    } else {
      throw new Error(
        `Cannot reach the backend at ${API_BASE_URL} (is the FastAPI backend running on port 8000? connection failed)`
      );
    }
  }

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const errJson = await res.json();
      if (errJson?.detail) {
        detail = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {}
    throw new Error(`Backend HTTP error (${res.status}): ${detail}`);
  }

  const data = (await res.json()) as HealthResponse;
  if (!data || data.status !== "healthy") {
    throw new Error(`Backend unhealthy: service status is '${data?.status || "unknown"}'`);
  }
  return data;
}

export async function getSiteConfig(siteId?: string): Promise<SiteConfigResponse> {
  return fetchWithFallback<SiteConfigResponse>(`/sites/${await siteIdOrCurrent(siteId)}/config`);
}

export async function updateSiteConfig(siteId: string, payload: SiteConfigPayload): Promise<SiteConfigResponse> {
  return fetchWithFallback<SiteConfigResponse>(`/sites/${siteId}/config`, {
    method: "PUT",
    body: JSON.stringify(payload)
  });
}

export async function getSite(siteId?: string): Promise<Site> {
  return fetchWithFallback<Site>(`/sites/${await siteIdOrCurrent(siteId)}`);
}

export async function updateSite(siteId: string, data: SiteUpdate): Promise<Site> {
  return fetchWithFallback<Site>(`/sites/${siteId}`, {
    method: "PUT",
    body: JSON.stringify(data)
  });
}

export async function getMachines(siteId?: string): Promise<Machine[]> {
  return fetchWithFallback<Machine[]>(`/sites/${await siteIdOrCurrent(siteId)}/machines`);
}

export async function updateMachines(siteId: string, machines: Machine[]): Promise<Machine[]> {
  return fetchWithFallback<Machine[]>(`/sites/${siteId}/machines`, {
    method: "PUT",
    body: JSON.stringify(machines)
  });
}

export async function getTariff(siteId?: string): Promise<Tariff> {
  return fetchWithFallback<Tariff>(`/sites/${await siteIdOrCurrent(siteId)}/tariff`);
}

export async function updateTariff(siteId: string, tariff: Tariff): Promise<Tariff> {
  return fetchWithFallback<Tariff>(`/sites/${siteId}/tariff`, {
    method: "PUT",
    body: JSON.stringify(tariff)
  });
}

export async function getSolarProfile(siteId: string | undefined = undefined, scenario: string = "sunny"): Promise<SolarProfile> {
  return fetchWithFallback<SolarProfile>(`/sites/${await siteIdOrCurrent(siteId)}/solar?scenario=${scenario}`);
}

export async function getBaseLoad(siteId?: string): Promise<number[]> {
  return fetchWithFallback<number[]>(`/sites/${await siteIdOrCurrent(siteId)}/base-load`);
}

export async function runOptimization(payload: {
  site_id?: string;
  scenario?: string;
  strategies?: string[];
  machines?: Machine[];
  tariff?: Tariff;
  p_max_grid_kw?: number;
}): Promise<OptimizationResponse> {
  const siteId = await siteIdOrCurrent(payload.site_id);
  return fetchWithFallback<OptimizationResponse>("/optimize", {
    method: "POST",
    body: JSON.stringify({ ...payload, site_id: siteId })
  });
}

export async function runSimulation(payload: {
  site_id?: string;
  scenario?: string;
  machines?: Machine[];
  tariff?: Tariff;
  solar_profile?: SolarProfile;
  p_max_grid_kw?: number;
}): Promise<OptimizationResponse> {
  const siteId = await siteIdOrCurrent(payload.site_id);
  return fetchWithFallback<OptimizationResponse>("/scenarios/simulate", {
    method: "POST",
    body: JSON.stringify({ ...payload, site_id: siteId })
  });
}

export async function getForecast(
  scenario: string = "sunny",
  source: string = "simulated"
): Promise<ForecastResponse> {
  return fetchWithFallback<ForecastResponse>(`/forecast?scenario=${encodeURIComponent(scenario)}&source=${encodeURIComponent(source)}`);
}

export async function getOptimizationRuns(siteId?: string): Promise<OptimizationRunSummary[]> {
  const query = siteId ? `?site_id=${encodeURIComponent(siteId)}` : "";
  return fetchWithFallback<OptimizationRunSummary[]>(`/runs${query}`);
}

export async function getOptimizationRun(runId: string): Promise<OptimizationRunDetail> {
  return fetchWithFallback<OptimizationRunDetail>(`/runs/${runId}`);
}

export async function checkBillReality(payload: BillRealityCheckRequest): Promise<BillRealityCheckResponse> {
  const siteId = await siteIdOrCurrent(payload.site_id);
  return fetchWithFallback<BillRealityCheckResponse>("/billing/reality-check", {
    method: "POST",
    body: JSON.stringify({ ...payload, site_id: siteId })
  });
}

export async function registerUser(payload: UserRegisterRequest): Promise<AuthTokenResponse> {
  const url = `${API_BASE_URL}/auth/register`;
  const isDev = process.env.NODE_ENV !== "production";
  let res: Response;

  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    if (isDev && API_BASE_URL.includes("localhost:8000")) {
      try {
        res = await fetch(url.replace("localhost:8000", "127.0.0.1:8000"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      } catch {
        const err = new Error("Unable to reach the authentication service. Remote service is unreachable.") as Error & { status?: number };
        err.status = 503;
        throw err;
      }
    } else {
      const err = new Error("Unable to reach the authentication service. Remote service is unreachable.") as Error & { status?: number };
      err.status = 503;
      throw err;
    }
  }

  if (!res.ok) {
    let detail = `Registration failed (${res.status})`;
    try {
      const errJson = await res.json();
      if (errJson?.detail) {
        detail = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {}

    const error = new Error(detail) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }

  const data = (await res.json()) as AuthTokenResponse;
  setStoredUserSession({
    access_token: data.access_token,
    token_type: data.token_type,
    expires_at: data.expires_at,
    user: data.user,
    claimed_site_id: data.claimed_site_id,
  });

  return data;
}

export async function loginUser(payload: UserLoginRequest): Promise<AuthTokenResponse> {
  const url = `${API_BASE_URL}/auth/login`;
  const isDev = process.env.NODE_ENV !== "production";
  let res: Response;

  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    if (isDev && API_BASE_URL.includes("localhost:8000")) {
      try {
        res = await fetch(url.replace("localhost:8000", "127.0.0.1:8000"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      } catch {
        const err = new Error("Unable to reach the authentication service. Remote service is unreachable.") as Error & { status?: number };
        err.status = 503;
        throw err;
      }
    } else {
      const err = new Error("Unable to reach the authentication service. Remote service is unreachable.") as Error & { status?: number };
      err.status = 503;
      throw err;
    }
  }

  if (!res.ok) {
    let detail = `Login failed (${res.status})`;
    try {
      const errJson = await res.json();
      if (errJson?.detail) {
        detail = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {}

    const error = new Error(detail) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }

  const data = (await res.json()) as AuthTokenResponse;
  setStoredUserSession({
    access_token: data.access_token,
    token_type: data.token_type,
    expires_at: data.expires_at,
    user: data.user,
    claimed_site_id: data.claimed_site_id,
  });

  return data;
}

