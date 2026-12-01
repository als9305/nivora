import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000, // 60-second timeout for multi-modal processing
});

/**
  * Check backend service status.
  */
export const healthCheck = async () => {
  const res = await api.get('/health');
  return res.data;
};

/**
  * Fetch DeepQShield model info and PQC security configuration.
  */
export const getModelInfo = async () => {
  const res = await api.get('/api/v1/deepfake/model/info');
  return res.data;
};

/**
  * Register new user account.
  */
export const registerUser = async (userData) => {
  const res = await api.post('/api/auth/register', userData);
  return res.data;
};

/**
  * Login existing user with password.
  */
export const loginUser = async (credentials) => {
  const res = await api.post('/api/auth/login', credentials);
  return res.data;
};

/**
 * Google OAuth 2.0 / OpenID Connect APIs
 */
export const getGoogleOAuthSessionApi = async () => {
  const res = await api.get('/api/auth/google/session');
  return res.data;
};

export const verifyGoogleTokenApi = async ({ id_token, state, nonce }) => {
  const res = await api.post('/api/auth/google/verify-token', {
    id_token,
    state,
    nonce
  });
  return res.data;
};

/**
  * Module 1: Check enrolled face template status for a user.
  */
export const getFaceTemplateStatus = async (userId) => {
  try {
    const res = await api.get(`/api/v1/face/template/${userId}`);
    return res.data;
  } catch (err) {
    return { enrolled: false, exists: false };
  }
};

/**
  * Module 1: Enroll face identity template using live webcam frames.
  */
export const enrollFaceApi = async (userId, imagesBase64, challenge = null, challengeEvidence = null) => {
  const res = await api.post('/api/v1/face/enroll', {
    user_id: userId,
    images_base64: Array.isArray(imagesBase64) ? imagesBase64 : [imagesBase64],
    challenge,
    challenge_evidence: challengeEvidence,
  });
  return res.data;
};

/**
  * Module 1: Verify probe face image against enrolled user face template.
  */
export const verifyFaceApi = async (userId, imageBase64, framesBase64 = null, sessionId = null) => {
  const res = await api.post('/api/v1/face/verify', {
    user_id: userId,
    image_base64: imageBase64,
    frames_base64: framesBase64,
    session_id: sessionId,
  });
  return res.data;
};

/**
  * Module 2: Check Face Liveness & Anti-Spoofing (Passive + Active Challenge-Response).
  */
export const checkFaceLiveness = async (framesBase64, userId = null, challenge = null, challengeEvidence = null, sessionId = null) => {
  const res = await api.post('/api/v1/liveness/check', {
    frames_base64: Array.isArray(framesBase64) ? framesBase64 : [framesBase64],
    user_id: userId,
    challenge: challenge,
    challenge_evidence: challengeEvidence,
    session_id: sessionId,
  });
  if (res.data && typeof res.data === 'object') {
    res.data._httpStatus = res.status;
  }
  return res.data;
};

/**
  * Module 3: Start short-lived anti-replay voice authentication session.
  */
export const startVoiceSession = async (userId = null, purpose = 'VERIFY') => {
  const res = await api.post('/api/v1/voice/session/start', {
    user_id: userId,
    purpose: purpose,
  });
  return res.data;
};

/**
  * Module 3: Verify live microphone audio recording against active session.
  */
export const verifyVoiceSession = async (sessionId, userId, audioBase64) => {
  const res = await api.post(`/api/v1/voice/session/${sessionId}/verify`, {
    user_id: userId,
    audio_base64: audioBase64,
  });
  return res.data;
};

/**
  * Module 3: Check enrolled voice template status for a user.
  */
export const getVoiceTemplateStatus = async (userId) => {
  try {
    const res = await api.get(`/api/v1/voice/template/${userId}`);
    return res.data;
  } catch (err) {
    return { enrolled: false, exists: false };
  }
};

/**
  * Module 3: Enroll speaker voice profile from a single 10-15s natural speech recording.
  */
export const enrollVoiceNaturalApi = async (userId, audioBase64) => {
  const res = await api.post('/api/v1/voice/enroll', {
    user_id: userId,
    audio_base64: audioBase64,
  });
  return res.data;
};

/**
  * Module 3: Enroll speaker voice profile from batch audio samples (>= 3).
  */
export const enrollVoiceApi = async (userId, samplesBase64) => {
  const res = await api.post('/api/v1/voice/enroll', {
    user_id: userId,
    audio_samples_base64: samplesBase64,
  });
  return res.data;
};

/**
  * Module 3: Enroll incremental single speaker voice sample (1, 2, or 3).
  */
export const enrollVoiceSampleApi = async (userId, audioB64, sampleIndex, totalSamples = 3, sessionId = null) => {
  const res = await api.post('/api/v1/voice/enroll', {
    user_id: userId,
    audio_b64: audioB64,
    sample_index: sampleIndex,
    total_samples: totalSamples,
    session_id: sessionId,
  });
  return res.data;
};

/**
  * Module 3: Direct voice verification endpoint.
  */
export const verifyVoiceApi = async (userId, audioBase64, sessionId = null) => {
  const res = await api.post('/api/v1/voice/verify', {
    user_id: userId,
    audio_base64: audioBase64,
    session_id: sessionId,
  });
  return res.data;
};

/**
  * Module 4: Deepfake Detection (DeepQShield Video Frame Analysis).
  */
export const analyzeVideoFrames = async (framesB64List, userId = null, sessionId = null) => {
  const res = await api.post('/api/v1/deepfake/video', {
    frames_base64: framesB64List,
    user_id: userId,
    session_id: sessionId,
  });
  return res.data;
};

/**
  * Module 4: Deepfake Detection (DeepQShield Base64 image frame analysis).
  */
export const analyzeImageBase64 = async (imageB64) => {
  const res = await api.post('/api/v1/deepfake/image', {
    image_base64: imageB64,
  });
  return res.data;
};

/**
  * Module 5: Final Verification (Unified Multimodal Fusion & Authentication Orchestrator Endpoint).
  */
export const authenticateMultimodalApi = async (payload) => {
  const res = await api.post('/api/v1/authenticate/multimodal', payload);
  return res.data;
};

/**
  * Retrieve authentication log history.
  */
export const getAuthHistory = async () => {
  const res = await api.get('/api/dashboard/history');
  return res.data;
};

/**
  * Retrieve completed DeepQShield analysis history.
  */
export const getDeepfakeHistory = async () => {
  try {
    const res = await api.get('/api/v1/deepfake/history');
    return res.data;
  } catch (err) {
    return { history: [] };
  }
};

/**
  * Retrieve dashboard statistics.
  */
export const getAuthStats = async () => {
  const res = await api.get('/api/dashboard/stats');
  return res.data;
};

/**
  * Retrieve analysis result by ID.
  */
export const getAnalysisResultById = async (analysisId) => {
  const res = await api.get(`/api/v1/deepfake/result/${analysisId}`);
  return res.data;
};

/**
  * Retrieve incident log by ID.
  */
export const getIncidentById = async (id) => {
  try {
    const res = await api.get(`/api/dashboard/log/${id}`);
    return res.data;
  } catch (err) {
    return null;
  }
};

/**
  * Execute attack simulation API.
  */
export const runSimulationApi = async (type = 'DEEPFAKE_ATTACK', email = 'demo@deepguard.sec') => {
  const res = await api.post(`/api/auth/simulate?simulation_type=${type}&email=${email}`);
  return res.data;
};

/**
  * Delete face template by user ID.
  */
export const deleteFaceTemplate = async (userId) => {
  const res = await api.delete(`/api/v1/face/template/${encodeURIComponent(userId)}`);
  return res.data;
};

/**
  * Delete voice template by user ID.
  */
export const deleteVoiceTemplate = async (userId) => {
  const res = await api.delete(`/api/v1/voice/template/${encodeURIComponent(userId)}`);
  return res.data;
};

/**
 * Authentication Session & Expiry Management APIs (Server-Authoritative Timer)
 */
export const startAuthSession = async (userId = null, ttlSeconds = 300, integrationRequestId = null) => {
  const res = await api.post('/api/v1/auth-session/start', {
    user_id: userId,
    ttl_seconds: ttlSeconds,
    integration_request_id: integrationRequestId
  });
  return res.data;
};

export const getAuthSessionStatus = async (sessionId) => {
  const res = await api.get(`/api/v1/auth-session/${sessionId}/status`);
  return res.data;
};

export const restartAuthSession = async (sessionId, userId = null, ttlSeconds = 300) => {
  const res = await api.post(`/api/v1/auth-session/${sessionId}/restart`, {
    user_id: userId,
    ttl_seconds: ttlSeconds
  });
  return res.data;
};

/**
 * Module 5 System Integration APIs (External Applications & Webhooks)
 */
export const listIntegrationApps = async (userId = null) => {
  const params = userId ? { user_id: userId } : {};
  const res = await api.get('/api/v1/integration/apps', { params });
  return res.data;
};

export const registerIntegrationApp = async (appData) => {
  const res = await api.post('/api/v1/integration/apps', appData);
  return res.data;
};

export const deleteIntegrationApp = async (appId) => {
  const res = await api.delete(`/api/v1/integration/apps/${appId}`);
  return res.data;
};

export const getIntegrationAuthStatus = async (requestId, clientId = null, clientSecret = null) => {
  const headers = {};
  if (clientId && clientSecret) {
    headers['X-Nivora-Client-Id'] = clientId;
    headers['X-Nivora-Client-Secret'] = clientSecret;
  }
  const res = await api.get(`/api/v1/integration/auth/status/${requestId}`, { headers });
  return res.data;
};

/**
 * Enterprise Demo Request Lead Capture
 */
export const requestDemoApi = async (demoData) => {
  const res = await api.post('/api/auth/demo-request', demoData);
  return res.data;
};

export const rotateAppSecretApi = async (appId) => {
  const res = await api.post(`/api/v1/integrations/apps/${appId}/rotate-secret`);
  return res.data;
};

export const revokeAppApi = async (appId) => {
  const res = await api.post(`/api/v1/integrations/apps/${appId}/revoke`);
  return res.data;
};

export const listVerificationPoliciesApi = async () => {
  const res = await api.get('/api/v1/integrations/policies');
  return res.data;
};

export const createVerificationPolicyApi = async (policyData) => {
  const res = await api.post('/api/v1/integrations/policies', policyData);
  return res.data;
};

export const createVerificationSessionApi = async (sessionData, credentials = null) => {
  const headers = {};
  if (credentials?.clientId && credentials?.clientSecret) {
    headers['X-Nivora-Client-Id'] = credentials.clientId;
    headers['X-Nivora-Client-Secret'] = credentials.clientSecret;
  }
  const res = await api.post('/api/v1/integrations/verification-sessions', sessionData, { headers });
  return res.data;
};

export const getVerificationSessionApi = async (sessionId) => {
  const res = await api.get(`/api/v1/integrations/verification-sessions/${sessionId}`);
  return res.data;
};

export const getVerificationResultApi = async (verificationId) => {
  const res = await api.get(`/api/v1/integrations/verification-results/${verificationId}`);
  return res.data;
};

export const getPublicVerificationKeyApi = async () => {
  const res = await api.get('/api/v1/integrations/public-key');
  return res.data;
};

export const getApiUsageMetricsApi = async (clientId = null) => {
  const params = clientId ? { client_id: clientId } : {};
  const res = await api.get('/api/v1/integrations/analytics/usage', { params });
  return res.data;
};

export const listWebhookDeliveriesApi = async (appId = null) => {
  const params = appId ? { app_id: appId } : {};
  const res = await api.get('/api/v1/integrations/webhooks/deliveries', { params });
  return res.data;
};

export const testWebhookPingApi = async (appId) => {
  const res = await api.post(`/api/v1/integrations/webhooks/test-ping?app_id=${encodeURIComponent(appId)}`);
  return res.data;
};

// ─────────────────────────────────────────────────────────────────────────────
// Real-World Platform Expansion API Endpoints
// ─────────────────────────────────────────────────────────────────────────────

// 1. Transaction-Bound Authentication
export const createTransactionBindingApi = async (bindingData) => {
  const res = await api.post('/api/v1/transactions/bindings', bindingData);
  return res.data;
};

export const verifyTransactionApprovalApi = async (assertionToken, expectedTransaction) => {
  const res = await api.post('/api/v1/transactions/verify-approval', {
    assertion_token: assertionToken,
    expected_transaction: expectedTransaction
  });
  return res.data;
};

// 2. Device Trust & Session Intelligence
export const listUserDevicesApi = async (userId) => {
  const res = await api.get('/api/v1/devices', { params: { user_id: userId } });
  return res.data;
};

export const registerDeviceApi = async (deviceData) => {
  const res = await api.post('/api/v1/devices/register', deviceData);
  return res.data;
};

export const revokeDeviceApi = async (deviceId, userId, reason = 'USER_REVOKED') => {
  const res = await api.post(`/api/v1/devices/${deviceId}/revoke?user_id=${encodeURIComponent(userId)}&reason=${encodeURIComponent(reason)}`);
  return res.data;
};

export const evaluateDeviceTrustApi = async (userId, telemetry) => {
  const res = await api.post('/api/v1/devices/evaluate-trust', { user_id: userId, telemetry });
  return res.data;
};

// 3. Secure Account Recovery
export const initiateAccountRecoveryApi = async (email, reason = 'LOST_DEVICE') => {
  const res = await api.post('/api/v1/recovery/initiate', { email, reason });
  return res.data;
};

export const verifyRecoveryChallengeApi = async (recoveryId, challengeCode) => {
  const res = await api.post(`/api/v1/recovery/${recoveryId}/verify-challenge`, { challenge_code: challengeCode });
  return res.data;
};

export const executeBiometricReenrollApi = async (recoveryId, reenrollData) => {
  const res = await api.post(`/api/v1/recovery/${recoveryId}/re-enroll`, reenrollData);
  return res.data;
};

// 4. Fraud Intelligence & Alerts
export const listFraudAlertsApi = async (tenantId = null, limit = 50) => {
  const params = { limit };
  if (tenantId) params.tenant_id = tenantId;
  const res = await api.get('/api/v1/fraud/alerts', { params });
  return res.data;
};

export const resolveFraudAlertApi = async (alertId, notes) => {
  const res = await api.post(`/api/v1/fraud/alerts/${alertId}/resolve`, { resolver_notes: notes });
  return res.data;
};

// 5. Privacy & Consent Controls
export const recordBiometricConsentApi = async (consentData) => {
  const res = await api.post('/api/v1/privacy/consent', consentData);
  return res.data;
};

export const getBiometricConsentStatusApi = async (userId) => {
  const res = await api.get('/api/v1/privacy/consent', { params: { user_id: userId } });
  return res.data;
};

export const purgeBiometricDataApi = async (userId, requesterId = 'self') => {
  const res = await api.delete('/api/v1/privacy/biometrics', { params: { user_id: userId, requester_id: requesterId } });
  return res.data;
};

export const getMinimalClaimsApi = async (sessionId, tenantId = 'default_tenant') => {
  const res = await api.get(`/api/v1/privacy/claims/${sessionId}`, { params: { tenant_id: tenantId } });
  return res.data;
};

// 6. Document & Identity Verification
export const verifyIdentityDocumentApi = async (docData) => {
  const res = await api.post('/api/v1/documents/verify', docData);
  return res.data;
};

// 7. Enterprise Analytics & Audit
export const getAnalyticsOverviewApi = async (tenantId = null) => {
  const params = tenantId ? { tenant_id: tenantId } : {};
  const res = await api.get('/api/v1/analytics/overview', { params });
  return res.data;
};

export const getModelPerformanceBenchmarksApi = async () => {
  const res = await api.get('/api/v1/analytics/model-performance');
  return res.data;
};

// 8. Industry-Specific Policy Templates
export const listPolicyTemplatesApi = async () => {
  const res = await api.get('/api/v1/policies/templates');
  return res.data;
};

export const applyPolicyTemplateApi = async (templateId, customName = null) => {
  const url = customName
    ? `/api/v1/policies/templates/${templateId}/apply?custom_name=${encodeURIComponent(customName)}`
    : `/api/v1/policies/templates/${templateId}/apply`;
  const res = await api.post(url);
  return res.data;
};

export default api;
