// Unfinished code and the chosen language, kept in this browser.

const LANGUAGE_KEY = "code-judge-language";
const draftKey = (slug: string, language: string) => `code-judge-draft-${slug}-${language}`;

export const readDraft = (slug: string, language: string) =>
  localStorage.getItem(draftKey(slug, language));

export function saveDraft(slug: string, language: string, code: string) {
  localStorage.setItem(draftKey(slug, language), code);
  localStorage.setItem(LANGUAGE_KEY, language);
}

export const readLanguage = () => localStorage.getItem(LANGUAGE_KEY);
export const saveLanguage = (language: string) => localStorage.setItem(LANGUAGE_KEY, language);
