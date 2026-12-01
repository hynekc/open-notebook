'use client'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useTranslation } from '@/lib/hooks/use-translation'
import { languages } from '@/lib/locales'
import { useOutputLanguageStore } from '@/lib/stores/output-language-store'

const AUTO = 'auto'

/** Language of generated content (Studio outputs); kept in this browser. */
export function OutputLanguageCard() {
  const { t } = useTranslation()
  const { outputLanguage, setOutputLanguage } = useOutputLanguageStore()
  return (
    <Card className="mb-6">
      <CardHeader>
        <CardTitle>{t('settings.outputLanguageTitle')}</CardTitle>
        <CardDescription>{t('settings.outputLanguageDesc')}</CardDescription>
      </CardHeader>
      <CardContent className="max-w-sm space-y-2">
        <Label htmlFor="output-language">{t('studio.languageLabel')}</Label>
        <Select value={outputLanguage || AUTO} onValueChange={(value) => setOutputLanguage(value === AUTO ? '' : value)}>
          <SelectTrigger id="output-language">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={AUTO}>{t('studio.languageAuto')}</SelectItem>
            {languages.map((item) => (
              <SelectItem key={item.code} value={item.code}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </CardContent>
    </Card>
  )
}
