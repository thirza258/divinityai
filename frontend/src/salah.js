/* Entry for the salah schedule page — pulls the Tailwind stylesheet through
   Vite's pipeline. */
import "./index.css";
import { loadLocale, translateDocument } from "./shared/i18n";

loadLocale().then(() => translateDocument());
