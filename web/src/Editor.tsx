import MonacoEditor, { loader } from "@monaco-editor/react";
import * as monaco from "monaco-editor/editor/editor.api";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";
import "monaco-editor/features/register.all";
import "monaco-editor/languages/definitions/register.all";
import { useTheme } from "./theme";

// Use our own copy of the editor instead of downloading one from another site.
self.MonacoEnvironment = { getWorker: () => new EditorWorker() };
loader.config({ monaco });

monaco.editor.defineTheme("judge-dark", {
  base: "vs-dark",
  inherit: true,
  rules: [
    { token: "comment", foreground: "7f8794" },
    { token: "keyword", foreground: "9aa7ff" },
    { token: "string", foreground: "7fd6a0" },
    { token: "number", foreground: "f5b971" },
  ],
  colors: { "editor.background": "#1b1b1e", "editor.lineHighlightBackground": "#232327" },
});
monaco.editor.defineTheme("judge-light", {
  base: "vs",
  inherit: true,
  rules: [
    { token: "comment", foreground: "5b6478" },
    { token: "keyword", foreground: "2f4bff" },
    { token: "string", foreground: "0b7a3e" },
    { token: "number", foreground: "b3400a" },
  ],
  colors: { "editor.background": "#ffffff", "editor.lineHighlightBackground": "#f3f5fa" },
});

type Props = {
  value: string;
  language: string;
  onChange?: (value: string) => void;
  readOnly?: boolean;
};

export default function Editor({ value, language, onChange, readOnly = false }: Props) {
  const { theme } = useTheme();
  return (
    <MonacoEditor
      className="editor"
      language={language}
      theme={`judge-${theme}`}
      value={value}
      onChange={(text) => onChange?.(text ?? "")}
      loading="Loading editor…"
      options={{
        ariaLabel: "Code",
        automaticLayout: true,
        readOnly,
        fontFamily: "'Martian Mono Variable', monospace",
        fontSize: 13,
        lineHeight: 1.7,
        minimap: { enabled: false },
        padding: { top: 16 },
        scrollBeyondLastLine: false,
      }}
    />
  );
}
