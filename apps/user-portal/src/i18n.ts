import i18n from "i18next";
import { initReactI18next } from "react-i18next";

/**
 * English is the source language and the keys are the English strings, so
 * untranslated text falls back to English. Add a language by adding a
 * resource bundle, e.g. resources.ko.translation = { "Start computing": "연산 시작" }.
 */
i18n.use(initReactI18next).init({
  lng: localStorage.getItem("universe.lang") ?? "en",
  fallbackLng: "en",
  resources: { en: { translation: {} } },
  keySeparator: false,
  nsSeparator: false,
  interpolation: { escapeValue: false },
});

export default i18n;
