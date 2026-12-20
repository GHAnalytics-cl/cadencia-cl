interface ProseTextProps {
  text: string;
  isJsonFormat?: boolean;
}

function tryPrettyJson(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed.startsWith("{") && !trimmed.startsWith("[")) return null;
  try {
    const parsed = JSON.parse(trimmed);
    return JSON.stringify(parsed, null, 2);
  } catch {
    return null;
  }
}

export function ProseText({ text, isJsonFormat = false }: ProseTextProps) {
  const prettyJson = isJsonFormat ? tryPrettyJson(text) : null;

  if (prettyJson) {
    return (
      <pre className="overflow-x-auto border border-[#D5DDE2] bg-[#F7F9F8] p-4 font-mono text-[13px] leading-[1.6] text-[#14191F]">
        <code>{prettyJson}</code>
      </pre>
    );
  }

  const paragraphs = text
    .replace(/\r\n/g, "\n")
    .trim()
    .split(/\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean);

  return (
    <div className="prose-manuscript">
      {paragraphs.map((para, idx) => {
        const lines = para.split("\n");
        return (
          <p key={idx}>
            {lines.map((line, lineIdx) => (
              <span key={lineIdx}>
                {line}
                {lineIdx < lines.length - 1 ? <br /> : null}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
