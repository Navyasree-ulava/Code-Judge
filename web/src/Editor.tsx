import MonacoEditor, { loader } from "@monaco-editor/react";
import * as monaco from "monaco-editor/editor/editor.api";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";
import "monaco-editor/features/register.all";
import "monaco-editor/languages/definitions/python/register";

// Use our own copy of the editor instead of downloading one from another site.
self.MonacoEnvironment = { getWorker: () => new EditorWorker() };
loader.config({ monaco });

monaco.editor.defineTheme("judge", {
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

type Props = { value: string; onChange: (value: string) => void };

export function Editor({ value, onChange }: Props) {
  return (
    <MonacoEditor
      className="editor"
      language="python"
      theme="judge"
      value={value}
      onChange={(text) => onChange(text ?? "")}
      loading="Loading editor…"
      options={{
        ariaLabel: "Python code",
        automaticLayout: true,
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
