export type Product = {
  id: number; category_key: string; brand: string; model: string; variant: string;
  specs: Record<string, string>; review_count: number; average_rating: number | null;
  latest_price: number | null; currency: string | null; price_observed_at: string | null;
};

export type Category = { key: string; name: string; product_count: number; aspects: Record<string, string> };

export type ImportPreview = {
  source_name: string; rows_seen: number; accepted: number; duplicates: number;
  rejected: number; distinct_products: number;
  category_keys: string[];
  rows: { line: number; status: string; reason: string }[];
};

export type ProductDetail = Product & {
  specification_sources: { attribute_key: string; value: string; source_name: string; source_url: string; observed_at: string }[];
  prices: { source_name: string; price: number; currency: string; observed_at: string; source_url: string }[];
  reviews: { id: number; source_name: string; source_url: string; text: string; rating: number | null; review_date: string }[];
  aspect_insights: { aspect_key: string; sentiment: string; evidence_count: number; confidence: number }[];
};

export type ModelStatus = {
  ready: boolean;
  evaluation: { macro_f1: number } | null;
  message?: string;
  categories?: string[];
};

export type Annotation = { aspect_key: string; sentiment: string; evidence: string };
export type AnnotationReview = {
  id: number; text: string; brand: string; model: string; variant: string;
  rating: number | null; source_url: string; annotations: Annotation[];
};
export type AnnotationQueue = {
  category: string; aspects: Record<string, string>; labels: string[];
  total: number; reviewed: number; reviews: AnnotationReview[];
};

export type SentimentReport = {
  product: { id: number; category_key: string; brand: string; model: string };
  total: number; with_text: number; rating_only: number; analyzed: number; pending: number;
  average_rating: number | null; counts: Record<"positive" | "neutral" | "negative", number>;
  headline: string; model_id: string; model_version: string;
  examples: Record<"positive" | "neutral" | "negative", {
    id: number; text: string; rating: number | null; source_url: string;
    review_date: string; variant: string; confidence: number;
  }[]>;
};
