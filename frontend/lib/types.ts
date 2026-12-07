export type ResponseType =
  | "fact"
  | "refusal"
  | "performance"
  | "pii_block"
  | "out_of_scope"
  | "greeting"
  | "error";

export interface Citation {
  title: string;
  url: string;
}

export interface ChatResponse {
  answer: string;
  citation: Citation | null;
  last_updated_from_sources: string | null;
  type: ResponseType;
  disclaimer: string;
}

export interface WelcomeResponse {
  welcome: string;
  examples: string[];
  disclaimer: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text?: string;
  response?: ChatResponse;
  error?: string;
}
