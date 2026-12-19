export type AnalysisImageType =
  | "leaf"
  | "whole_plant"
  | "flower"
  | "fruit"
  | "stem"
  | "soil"
  | "environment"
  | "other";

export type CaptureRole = "detail" | "overview" | "legacy";

export interface ImageQualityMetrics {
  capture_role?: CaptureRole;
  width?: number;
  height?: number;
  blur_score?: number;
  avg_brightness?: number;
  foliage_coverage?: number;
  resolution_adequate?: boolean;
  is_usable?: boolean;
  can_identify_reliably?: boolean;
  quality_tier?: "good" | "acceptable" | "low" | "unusable";
  warnings?: string[];
}

export interface PlantImageSummary {
  id: string;
  image_type: AnalysisImageType;
  capture_role?: CaptureRole;
  mime_type: string;
  file_size: number;
  image_url: string;
  quality_metrics?: ImageQualityMetrics | null;
  created_at: string;
}

export interface UserDeclaredPlant {
  common_name: string | null;
  scientific_name: string | null;
  cultivar: string | null;
}

export interface TaxonomicReconciliation {
  status: string;
  confidence_tier: "high" | "moderate" | "low" | "inconclusive" | string;
  raw_provider_score: number | null;
  top_margin: number | null;
  evidence_support_index?: number | null;
  calibrated_probability?: number | null;
  calibration_status?: "not_empirically_validated" | "experimental" | "empirically_validated" | string;
  calibration_note?: string | null;
  missing_evidences?: string[];
  evidence_breakdown?: Record<string, unknown>;
  divergence_detected: boolean;
  user_alignment: string;
  user_declared_resolved_scientific_name: string | null;
  user_declared_resolved_family: string | null;
  favorable_evidence: string[];
  contrary_evidence: string[];
  limitations: string[];
  requires_new_photos: boolean;
  summary_notice: string;
}

export interface ProviderExecutionSummary {
  provider: string;
  model: string | null;
  operation: string;
  status: string;
  latency_ms: number;
  error_category: string | null;
}

export interface BotanicalAlternative {
  scientific_name: string;
  common_name: string | null;
  family: string | null;
  genus: string | null;
  confidence_score: number;
}

export interface MorphologicalProfile {
  leaf_shape?: string;
  coloration?: string;
  visual_texture?: string;
  venation?: string;
  margins?: string;
  leaf_arrangement?: string;
  plant_structure?: string;
  apparent_growth_stage?: string;
  cross_photo_compatibility?: string;
}

export interface PhytosanitaryHypothesis {
  category?: string;
  label?: string;
  certainty?: string;
  qualitative_confidence?: "low" | "medium" | "high" | string;
  supporting_symptoms?: string[];
  non_matching_symptoms?: string[];
  other_possible_causes?: string[];
  confirmation_method?: string | null;
  reference_ids?: string[];
}

export interface NutritionalHypothesis {
  nutrient: string;
  leaf_age_affected?: string;
  symptom_pattern: string;
  status: "compatible_symptom" | "hypothesis" | "requires_lab_confirmation" | string;
  qualitative_confidence?: "low" | "medium" | "high" | string;
  supporting_symptoms?: string[];
  non_matching_symptoms?: string[];
  confirmation_method?: string;
  reference_ids?: string[];
}

export interface AlternativeHypothesis {
  cause: string;
  rationale: string;
  qualitative_confidence?: "low" | "medium" | "high" | string;
}

export interface ScientificReference {
  ref_id: string;
  source_name: string;
  source_tier: "institutional_curated" | "peer_reviewed_api" | "taxonomic_authority" | string;
  topic: string;
  title: string;
  url: string;
  retrieved_at: string;
  summary?: string | null;
}

export interface HealthDiagnostic {
  general_health: string;
  visible_symptoms: string[];
  possible_diseases: PhytosanitaryHypothesis[];
  water_stress_indicators: {
    assessment?: string;
    visual_note?: string;
  };
  recommendations: string[];
  confidence_level: string;
  morphological_profile?: MorphologicalProfile | null;
  nutritional_hypotheses?: NutritionalHypothesis[];
  alternative_hypotheses?: AlternativeHypothesis[];
  created_at?: string | null;
}

export interface EnvironmentalAssessment {
  apparent_soil_characteristics: {
    image_context?: string;
    surface_texture?: string;
    compaction_signs?: string;
    growth_space_note?: string;
    visual_note?: string;
    unverifiable_factors?: string[];
  };
  lighting_assessment: string;
  drainage_assessment: string;
  cultivation_recommendations: string[];
  limitations: string;
  created_at?: string | null;
}

export interface PlantAnalysisSummary {
  id: string;
  user_id: string;
  status: string;
  botanical_species_id: string | null;
  scientific_name: string | null;
  common_name: string | null;
  family: string | null;
  genus: string | null;
  confidence_score: string | number | null;
  thumbnail_url: string | null;
  image_count?: number;
  taxonomic_divergence_detected?: boolean;
  user_declared_plant?: UserDeclaredPlant | null;
  created_at: string;
  updated_at: string;
}

export interface PlantAnalysisDetail extends PlantAnalysisSummary {
  gbif_taxon_key: number | null;
  taxonomic_rank: string | null;
  identification_provider: string | null;
  identification_notice: string | null;
  diagnosis_provider?: string | null;
  diagnosis_model?: string | null;
  diagnosis_used_fallback?: boolean;
  diagnosis_error_category?: string | null;
  diagnosis_notice?: string | null;
  providers_participated?: ProviderExecutionSummary[];
  reconciliation?: TaxonomicReconciliation | null;
  images: PlantImageSummary[];
  alternatives: BotanicalAlternative[];
  health_diagnostic: HealthDiagnostic | null;
  environmental_assessment: EnvironmentalAssessment | null;
  scientific_references?: ScientificReference[];
  knowledge_warnings?: string[];
}

export interface PlantAnalysisListResponse {
  items: PlantAnalysisSummary[];
  count: number;
  total: number;
}

export interface DashboardStats {
  total_analyses: number;
  identified_species_count: number;
  recent_analyses_7d: number;
  conclusive_analyses_count: number;
}

export interface DualPhotoUploadPayload {
  detailImage: File;
  overviewImage: File;
  userDeclaredCommonName?: string;
  userDeclaredScientificName?: string;
  userDeclaredCultivar?: string;
  idempotencyKey?: string;
}
