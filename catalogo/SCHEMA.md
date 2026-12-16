# Esquema do catálogo

Cada fonte em `fontes.json` é um objeto com:

| Campo | Descrição |
|---|---|
| `id` | slug único, ex.: `sandbank-2023-bmj-project-aim` |
| `titulo`, `autores`, `ano`, `veiculo` | metadados |
| `tipo` | `diretriz`, `revisao_sistematica`, `meta_analise`, `ensaio_clinico`, `coorte`, `vigilancia`, `politica_publica`, `comentario` |
| `nivel_evidencia` | ver abaixo |
| `temas` | lista: `intervencao_precoce`, `diagnostico`, `prognostico`, `epidemiologia`, `politica_br`, `abordagem_naturalista`, `aba`, `comunicacao`, `controversia`... |
| `faixa_etaria` | `0-3`, `3-5`, `6-12`, `13-18`, `adulto`, `todas` |
| `idioma` | `en`, `pt` |
| `url`, `doi`, `pmid` | localizadores (quando existirem) |
| `acesso` | `aberto`, `pago`, `desconhecido` |
| `status_verificacao` | `identificado_via_busca`, `pagina_lida` (página oficial), `resumo_lido` (só o abstract) ou `texto_lido`. Uso interno: não aparece no site. |
| `achados_via_busca` | o que foi obtido até o nível indicado em `status_verificacao` |
| `limitacoes_conhecidas` | ressalvas apontadas pela própria fonte ou por revisões. Aparece no site: só o que interessa ao leitor, sem nota sobre o que foi ou não lido |
| `verificar` | o que falta conferir e notas sobre a leitura (uso interno, não aparece no site) |
| `lido_em` | data da leitura do texto completo |

## Níveis de evidência (uso no agente)
- **A** — meta-análise/revisão sistemática de ECRs, ou diretriz formal baseada nelas.
- **B** — ECR individual bem conduzido, ou coorte longitudinal robusta.
- **C** — estudos observacionais, vigilância epidemiológica, consenso de especialistas.
- **D** — comentário, opinião, política sem avaliação de eficácia.
- **N/A** — contexto (política pública, legislação).

O nível descreve o **desenho**, não a verdade do achado. Revisões com baixa certeza (ex.: GRADE baixo) devem dizer isso na resposta.

## Regra de ouro do agente
Se `status_verificacao` ≠ `texto_lido`, o agente só pode afirmar o que está em `achados_via_busca` e deve sinalizar "resumo ainda não verificado no texto completo".

## Afirmações (`afirmacoes.json`)
Cada item: `id`, `tema`, `curta`, `texto`, `selo` (`consolidado`, `promissor`, `debate`, `consenso`, `insuficiente`, `contra`), `idade`, `porque`, `numeros`, `ressalva`, `fontes` (ids de `fontes.json`) e `avaliado_em`. `texto` é sempre uma pergunta de sim ou não, e o selo mede o apoio à resposta "sim". Opcional: `historico`, com mudança de selo (`data`, `de`, `para`, `motivo`) ou de pergunta (`data`, `texto_anterior`, `motivo`). Selo só com fonte `texto_lido`.
