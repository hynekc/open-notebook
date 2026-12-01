import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface OutputLanguageState {
  /** App language code for generated content; '' = the language of the sources */
  outputLanguage: string
  setOutputLanguage: (language: string) => void
}

// Language of Studio outputs, remembered in this browser (Settings and the
// Studio dialogs change it)
export const useOutputLanguageStore = create<OutputLanguageState>()(
  persist(
    (set) => ({
      outputLanguage: '',
      setOutputLanguage: (outputLanguage) => set({ outputLanguage }),
    }),
    { name: 'output-language-storage' }
  )
)
