// Everything the notebook needs from TipTap, as one file that works offline (no CDN).
import { Editor } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import Placeholder from "@tiptap/extension-placeholder";
import { Markdown } from "tiptap-markdown";

window.MingoEditor = { Editor, StarterKit, Placeholder, Markdown };
