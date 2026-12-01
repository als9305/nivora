# NIVORA Architectural Specification

## Multimodal Biometric Zero-Trust Authentication & Deepfake Defense System

---

## 1. Executive Summary

Nivora is an enterprise-grade multimodal authentication platform providing continuous zero-trust verification. By fusing five orthogonal biometric and cryptographic security gates into a server-authoritative verification pipeline, Nivora protects sensitive operational infrastructure against deepfakes, presentation attacks (spoofs), voice clones, and credential replays.

```
       ┌────────────────────────────────────────────────────────┐
       │                   NIVORA WORKFLOW                      │
       └────────────────────────────────────────────────────────┘
                                 │
     ┌───────────────────────────┴───────────────────────────┐
     ▼                                                       ▼
[Public Homepage]                                   [External Application]
     │                                                       │
     ▼                                                       ▼
[Login / Register]                                 [API Client Credentials]
     │                                                       │
     ▼                                                       ▼
[Protected Dashboard] ───────────► [Auth Session] ◄──────────┘
                                         │ (300s Server TTL)
                                         ▼
                 ┌───────────────────────────────────────┐
                 │          5 VERIFICATION GATES         │
                 ├───────────────────────────────────────┤
                 │ Gate 1: Face Identity (512-d Inception)│
                 │ Gate 2: Face Liveness & Kinematics    │
                 │ Gate 3: Voice Identity & Audio PAD    │
                 │ Gate 4: DeepQShield Deepfake Detection│
                 │ Gate 5: Module 5 Fusion & Attestation │
                 └───────────────────────────────────────┘
                                         │
                                         ▼
                     ┌───────────────────────────────────────┐
                     │ Server-Authoritative Decision:        │
                     │ ALLOW or DENY                         │
                     │ Calibrated Confidence & Signed JWT    │
                     └───────────────────────────────────────┘
```

---

## 2. Five Verification Gates

### Gate 1: Face Identity Verification
- **Architecture**: Inception-ResNet-v1 backbone pre-trained on VGGFace2 / CASIA-Webface.
- **Biometric Embedding**: 512-dimensional $L_2$-normalized vector.
- **Probe Acquisition**: Candidate burst frame acquisition selects the highest-quality frames from a 8-frame settled burst, preventing momentary head tilt and shadow blur from causing false rejections under normal office lighting.
- **Enrollment Template**: Multi-sample centroid encrypted with AES-256-GCM AEAD at rest.
- **Validated Decision Threshold**: $\tau_{\text{face}} = 0.6500$ cosine similarity.

### Gate 2: Face Liveness & Anti-Spoofing Detection
- **Architecture**: Dual-stream passive RGB optical micro-motion tracker paired with randomized active challenge kinematics (head yaw turning left/right).
- **Presentation Attack Defense**: Detects print attacks, 2D photograph screens, curved 3D masks, and video playback injection.
- **Validated Decision Threshold**: $\tau_{\text{liveness}} = 0.5000$.

### Gate 3: Voice Identity & Audio PAD
- **Speaker Architecture**: SpeechBrain ECAPA-TDNN (Emphasized Channel Attention, Propagation, and Aggregation in Time-Delay Neural Networks) generating a 192-dimensional speaker embedding.
- **Audio PAD Architecture**: Light Convolutional Neural Network (LCNN) evaluating high-frequency spectral artifacts, synthetic vocoder signatures, and audio playback.
- **Anti-Replay Mechanism**: Single-use randomized challenge phrase bound to the 300-second server session.
- **Validated Decision Thresholds**:
  - Speaker Identity: $\tau_{\text{speaker}} = 0.6500$ cosine similarity.
  - Audio PAD: $\tau_{\text{pad}} = 0.5000$ bona fide probability.

### Gate 4: DeepQShield Deepfake Detection
- **Architecture**: ResNeXt50_32x4d spatial-frequency network equipped with dual 256-dimensional Learning-With-Errors (LWE) inspired lattice layers and channel-spatial attention blocks.
- **Detection Scope**: Identifies boundary seam blending, moiré frequency grid anomalies, diffusion artifacts, and face-swap generative model traces.
- **Validated Decision Thresholds**:
  - Authentic / Real: $\le 0.4000$ fake probability.
  - Deepfake / Synthetic: $\ge 0.5000$ fake probability.

### Gate 5: Final Verification & Integration Layer
- **Role**: Server-authoritative policy evaluation, Bayesian evidence fusion, audit logging, and external attestation issuance.
- **Authority**: Module 5 has sovereign decision power. External applications cannot bypass or independently lower security decisions.

---

## 3. Calibrated Statistical Confidence Calculation

Nivora eliminates naive linear scaling ($s / \tau$) which artificially awarded 100% confidence to marginal scores. Instead, Nivora uses **Bayesian Sigmoid Posterior Probability Calibration** with **Epistemic Uncertainty Penalization**:

### 1. Calibrated Gate Posterior Probabilities
Each raw module metric $s_i$ is mapped to a posterior confidence probability $P(E_i)$ using a steepness-calibrated sigmoid centered at its validated threshold $\tau_i$:

$$P(E_i) = \frac{1}{1 + \exp\left(-k_i \cdot (s_i - \tau_i)\right)}$$

For Deepfake Detection (where lower score denotes authentic):
$$P(E_{\text{fake}}) = \frac{1}{1 + \exp\left(k_{\text{fake}} \cdot (s_{\text{fake}} - \tau_{\text{fake}})\right)}$$

- Face Identity: $\tau=0.65, k=14.0$
- Face Liveness: $\tau=0.50, k=12.0$
- Speaker Identity: $\tau=0.65, k=14.0$
- Audio PAD: $\tau=0.50, k=12.0$
- Deepfake: $\tau=0.40, k=12.0$

### 2. Epistemic Uncertainty Penalization
Scores that fall close to boundary thresholds carry higher model epistemic uncertainty. Nivora penalizes borderline scores using a Gaussian uncertainty dampener:

$$U_i = 1.0 - \exp\left(-\left(\frac{|s_i - \tau_i|}{\sigma_i}\right)^2\right)$$

Where $\sigma_i = 0.08$. If $|s_i - \tau_i| \approx 0$, $U_i \to 0$, reducing effective confidence by up to $15\%$.

### 3. Multi-Evidence Weighted Composite
The overall confidence score is computed as an evidence-weighted sum across all mandatory biometric domains:

$$C_{\text{composite}} = \sum_{i=1}^{5} w_i \cdot P(E_i) \cdot \left(1.0 - 0.15 \cdot (1 - U_i)\right)$$

Where domain weights reflect independent information entropy:
- Face Identity: $w_1 = 0.25$
- Face Liveness: $w_2 = 0.25$
- Deepfake Defense: $w_3 = 0.25$
- Speaker Identity: $w_4 = 0.15$
- Audio PAD: $w_5 = 0.10$

### 4. Zero-Trust Hard Gating
If **any** mandatory gate fails (e.g. liveness fails, voice mismatch, or deepfake detected), the composite confidence is strictly clamped to:

$$C_{\text{final}} = 0.0000 \quad \text{and Decision} = \text{DENY}$$

Authentication is never granted on average performance. All mandatory gates must pass.
