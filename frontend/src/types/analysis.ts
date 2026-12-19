export type AnalysisImageType =
  | "leaf"
  | "whole_plant"
  | "flower"
  | "fruit"
  | "stem"
  | "soil"
  | "environment"
  | "other";

export interface PlantImageSummary {
  id: string;
  image_type: AnalysisImageType;
  mime_type: string;
  file_size: number;
  image_url: string;
  created_at: string;
}

export interface BotanicalAlternative {
  scientific_name: string;
  common_name: string | null;
  family: string | null;
  genus: string | null;
  confidence_score: number;
}

export interface HealthDiagnostic {
  general_health: string;
  visible_symptoms: string[];
  possible_diseases: Array<{
    category?: string;
    label?: string;
    certainty?: string;
  }>;
  water_stress_indicators: {
    assessment?: string;
    visual_note?: string;
  };
  recommendations: string[];
  confidence_level: string;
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
  diagnosis_notice?: string | null;
  images: PlantImageSummary[];
  alternatives: BotanicalAlternative[];
  health_diagnostic: HealthDiagnostic | null;
  environmental_assessment: EnvironmentalAssessment | null;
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
