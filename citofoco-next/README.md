# CitoFoco em Next.js

Interface de revisão citológica com Next.js App Router e o preset shadcn/ui b7Br7G7Ci (Maia, Mist, Emerald e Inter).

## Executar localmente

Na raiz do repositório, com as dependências Python instaladas e o banco e os pesos em local, inicie a API:

~~~powershell
python -m prioriza.server --port 8765
~~~

Em outro terminal, na raiz:

~~~powershell
npm --prefix citofoco-next ci
npm --prefix citofoco-next run dev -- --hostname 127.0.0.1 --port 3000
~~~

Abra [CitoFoco](http://127.0.0.1:3000). Para servir a compilação de produção:

~~~powershell
npm --prefix citofoco-next run build
npm --prefix citofoco-next run start -- --hostname 127.0.0.1 --port 3000
~~~

O Next encaminha /api ao Flask em http://127.0.0.1:8765. Para usar outra origem, defina CITOFOCO_API_ORIGIN antes de iniciar o modo de desenvolvimento ou de compilar para produção.

A biblioteca, a lâmina e o campo têm endereços próprios. Os componentes de interface estão em components, e o controlador em lib/station-controller.js mantém as interações do visor, como o arraste das células e das divisões.

## Demonstração com inferência ao vivo

Abra uma lâmina na biblioteca. Os campos pendentes são analisados em sequência, com progresso visível. Você pode abrir um campo enquanto o restante da lâmina é processado. Ao voltar a uma lâmina já analisada, as predições salvas permanecem disponíveis.

Para repetir a demonstração a partir de 0%, inicie a API com um banco novo, por exemplo `python -m prioriza.server --database local/demo-nova.sqlite3`. O perfil padrão usa `local/weights/detector-retreinado.pt` e `local/weights/classifier-1.pt`.
