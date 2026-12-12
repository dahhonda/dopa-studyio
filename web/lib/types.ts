/** schemas/post_generation.schema.json の Quiz に対応する。 */
export type Quiz = {
  question: string;
  choices: string[];
  answer_index: number;
  explanation: string;
};

export type PostStyle = "surprise" | "question" | "tips" | "quiz";

/** feed_posts ビューの 1 行。 */
export type FeedPost = {
  id: string;
  material_id: string;
  knowledge_item_id: string;
  style: PostStyle;
  body: string;
  detail: string;
  quiz: Quiz | null;
  page_refs: number[];
  created_at: string;
  topics: string[];
  importance: number;
  material_title: string;
  account_name: string | null;
  account_avatar_seed: string | null;
};

export type ReactionKind = "like" | "bookmark" | "not_interested";

export type Reaction = {
  post_id: string;
  kind: ReactionKind;
  created_at: string;
};
