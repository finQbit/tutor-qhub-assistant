import React from 'react';
import Markdown from 'react-markdown';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';

const mathOptions = { trust: false, maxSize: 20, maxExpand: 1000, errorColor: 'currentColor' };

/** Render model output as Markdown and math, without enabling embedded HTML. */
export default function AssistantAnswer({ children }) {
  return (
    <div className="qhub-chat__answer">
      <Markdown skipHtml remarkPlugins={[remarkMath]} rehypePlugins={[[rehypeKatex, mathOptions]]}>
        {children}
      </Markdown>
    </div>
  );
}
