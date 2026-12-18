"""
Nivora Industry-Specific Security Policy Templates.
Provides tailored security postures for Banking/Fintech, Enterprise Workforce,
Healthcare (HIPAA), Education/Remote Proctoring, and E-commerce/Retail.
"""

from typing import Dict, Any, List, Optional
from app.services.policy_engine import DynamicPolicyEngine


INDUSTRY_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "tpl_banking_fintech": {
        "template_id": "tpl_banking_fintech",
        "name": "Banking & High-Value Fintech Policy",
        "industry": "BANKING_AND_FINTECH",
        "description": "High-assurance security posture for financial institutions, wire transfers, and core banking.",
        "required_modules": ["face_identity", "face_liveness", "voice_identity", "deepfake_detection"],
        "thresholds": {
            "min_face_similarity": 0.70,
            "min_liveness_score": 0.60,
            "min_voice_similarity": 0.70,
            "max_deepfake_probability": 0.30
        },
        "max_risk_allowed": 25.0,
        "requires_transaction_binding": True,
        "session_ttl_seconds": 300,
        "step_up_on_new_device": True,
        "regulatory_disclaimer": "Template provides recommended controls for FFIEC and PSD2 compliance but requires independent institutional audit."
    },
    "tpl_enterprise_workforce": {
        "template_id": "tpl_enterprise_workforce",
        "name": "Enterprise Workforce & Admin SSO",
        "industry": "ENTERPRISE_SOFTWARE",
        "description": "Zero-trust workforce identity security for corporate SSO, privileged administration, and remote workforce access.",
        "required_modules": ["face_identity", "face_liveness", "voice_identity"],
        "thresholds": {
            "min_face_similarity": 0.65,
            "min_liveness_score": 0.50,
            "min_voice_similarity": 0.60,
            "max_deepfake_probability": 0.40
        },
        "max_risk_allowed": 35.0,
        "requires_transaction_binding": False,
        "session_ttl_seconds": 600,
        "step_up_on_new_device": True,
        "regulatory_disclaimer": "Designed around NIST SP 800-63B Authenticator Assurance Level 3 (AAL3) guidelines."
    },
    "tpl_healthcare_hipaa": {
        "template_id": "tpl_healthcare_hipaa",
        "name": "Healthcare & Patient Health Records (HIPAA)",
        "industry": "HEALTHCARE",
        "description": "Strict patient privacy controls, explicit biometric consent verification, and e-prescription protection.",
        "required_modules": ["face_identity", "face_liveness"],
        "thresholds": {
            "min_face_similarity": 0.68,
            "min_liveness_score": 0.55,
            "min_voice_similarity": 0.60,
            "max_deepfake_probability": 0.35
        },
        "max_risk_allowed": 28.0,
        "requires_transaction_binding": False,
        "session_ttl_seconds": 450,
        "enforce_biometric_consent": True,
        "regulatory_disclaimer": "Aligns with HIPAA Security Rule 45 CFR § 164.312(d) audit controls; institutional compliance validation required."
    },
    "tpl_education_proctoring": {
        "template_id": "tpl_education_proctoring",
        "name": "Education & Remote Exam Proctoring",
        "industry": "EDUCATION",
        "description": "Continuous student identity verification, multi-face anomaly alerts, and anti-deepfake webcam monitoring.",
        "required_modules": ["face_identity", "face_liveness", "deepfake_detection"],
        "thresholds": {
            "min_face_similarity": 0.60,
            "min_liveness_score": 0.45,
            "min_voice_similarity": 0.50,
            "max_deepfake_probability": 0.45
        },
        "max_risk_allowed": 45.0,
        "requires_transaction_binding": False,
        "session_ttl_seconds": 3600,  # 1 hour exam session
        "step_up_on_new_device": False,
        "regulatory_disclaimer": "Designed for higher-education proctoring and certification exams."
    },
    "tpl_ecommerce_retail": {
        "template_id": "tpl_ecommerce_retail",
        "name": "E-Commerce & High-Risk Checkout",
        "industry": "ECOMMERCE_RETAIL",
        "description": "Frictionless checkout for low amounts with adaptive biometric step-up for orders exceeding threshold or new shipping addresses.",
        "required_modules": ["face_identity", "face_liveness"],
        "thresholds": {
            "min_face_similarity": 0.60,
            "min_liveness_score": 0.45,
            "min_voice_similarity": 0.50,
            "max_deepfake_probability": 0.50
        },
        "max_risk_allowed": 50.0,
        "requires_transaction_binding": True,
        "session_ttl_seconds": 300,
        "step_up_on_new_device": True,
        "regulatory_disclaimer": "Optimized to balance low checkout friction with CNP (Card-Not-Present) chargeback fraud reduction."
    }
}


class IndustryTemplatesService:
    """Manages industry template retrieval and tenant policy instantiation."""

    @classmethod
    def list_templates(cls) -> List[Dict[str, Any]]:
        return list(INDUSTRY_TEMPLATES.values())

    @classmethod
    def get_template(cls, template_id: str) -> Optional[Dict[str, Any]]:
        return INDUSTRY_TEMPLATES.get(template_id)

    @classmethod
    def instantiate_template_as_policy(
        cls,
        template_id: str,
        custom_name: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Instantiates an industry template as an active, customizable tenant verification policy."""
        tpl = cls.get_template(template_id)
        if not tpl:
            raise ValueError(f"Industry template '{template_id}' not found.")

        policy_doc = {
            "name": custom_name or tpl["name"],
            "description": tpl["description"],
            "required_modules": tpl["required_modules"],
            "thresholds": tpl["thresholds"],
            "max_risk_allowed": tpl["max_risk_allowed"],
            "requires_transaction_binding": tpl.get("requires_transaction_binding", False),
            "session_ttl_seconds": tpl.get("session_ttl_seconds", 300),
            "step_up_on_new_device": tpl.get("step_up_on_new_device", False),
            "metadata": {
                "template_source": template_id,
                "industry": tpl["industry"],
                "regulatory_disclaimer": tpl["regulatory_disclaimer"]
            }
        }

        created = DynamicPolicyEngine.create_policy(policy_doc, organization_id=organization_id)
        return created
