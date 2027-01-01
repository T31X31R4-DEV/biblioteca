# Biblioteca 1.10.0

Guarda documentos em qualquer formato, lê o texto (com OCR em português e inglês), classifica com a K-ia, procura, baixa e faz backup criptografado no Google Drive.

## Instalar

Precisa da K-ia **6.7.74** ou mais nova (é a versão que ganhou a rota de análise).

```sh
cd /opt && unzip biblioteca-1.10.0.zip && cd biblioteca
docker compose up -d --build     # no Mac: docker compose -f docker-compose.yml -f docker-compose.mac.yml up -d --build
docker logs biblioteca          # mostra o código de primeiro acesso
```

Abra `http://SEU-SERVIDOR:9180`, digite o código e crie a senha. Depois:

1. **Configurações → K-ia.** No painel da K-ia, aba Aplicações, crie a aplicação "biblioteca" com "pode perguntar". Cole o token e o endereço da rede de casa (ex.: `http://10.14.10.240:9080`).
2. **Backup.** Siga os três passos da tela.

Não existe arquivo `.env`. A aba **Configurações** tem o local dos documentos, a K-ia, a pasta de entrada, o tamanho máximo, a lixeira, o OCR, o fuso, a Cloudflare e a senha, e tudo vale na hora.
Só a porta fica no `docker-compose.yml`, porque quem a abre é o Docker.

## Onde os documentos ficam

- O padrão é o disco local, na pasta `documentos/`. Para mudar: **Configurações → Local dos documentos → Escolher outra pasta**.
- Abre uma janela com as pastas da máquina. Navegue ou digite o caminho (ex.: `/dados/NAS/biblioteca`). As pastas do sistema não aparecem.
- Para isso o contêiner enxerga o disco da máquina, mas o programa roda como usuário comum e só grava onde esse usuário pode. Para liberar só um lugar, troque a linha `/:/maquina:rslave` no `docker-compose.yml`.
- Na mudança, cada documento é copiado e conferido (SHA-256), e só no fim a Biblioteca passa a usar a pasta nova. Se algo falhar, nada muda.
- Cada arquivo fica em `ano/mês/nome.ext` no **formato original**, com o mesmo conteúdo, nome e data. Dá para abrir direto na pasta, sem a Biblioteca. Nada é convertido, compactado nem criptografado ali.
- **Pastas:** arraste a pasta para a tela ou use "Enviar pasta". Todas as subpastas vão junto. Ficam de fora só arquivos vazios, os do sistema (`.DS_Store`, `Thumbs.db`) e as pastas `.git`.
- **Arquivo igual** (mesmo conteúdo): é copiado por cima do que já existe, sem duplicar, mesmo que tenha outro nome.
- **Mesmo nome, conteúdo diferente:** ficam as duas versões. No disco, a segunda vira `nome (2).ext`, e a tela mostra "versão 2 de 2" ao lado do nome. Arquivos de mesmo nome vindos de pastas diferentes contam como documentos separados.
- Não renomeie nem mova arquivos dentro dessa pasta: a Biblioteca deixaria de achá-los.
- O catálogo (`dados/`) fica sempre no disco da máquina: banco SQLite em pasta de rede corrompe.
- Se o NAS cair, a Biblioteca percebe (falta o arquivo `.biblioteca`), para de gravar e não faz backup de pasta vazia. Quando ele volta, ela continua sozinha.
- Se a tela disser que não pode gravar na pasta, rode na máquina o comando `chown` que ela mostra. Em NAS por SMB o `chown` não vale: monte com `uid=1000,gid=1000`.

**Pasta de entrada:** o que cair em `entrada/` (scanner, celular, rede) é guardado e sai de lá.

## Para onde vai o texto

| Documento | Quem analisa |
|---|---|
| Médico, pessoal, sigiloso, ou qualquer um em que haja dúvida | Só IA local (Ollama ou LM Studio cadastrado na K-ia) |
| Claramente técnico, sem sinal de dado pessoal | IA local ou de nuvem, conforme a K-ia |

Sem IA local, os sigilosos ficam só na classificação por palavras-chave e esperam. Em Configurações dá para escolher "Só IA local" ou "Sem IA". A K-ia não guarda nem aprende com o texto dos documentos.

## Arquivos binários

O tipo é conferido pelo **conteúdo**, não pelo nome. Entram como documento: PDF, imagens, Office, LibreOffice, e-mail, texto, código e `.zip` sem programas dentro. Áudio e vídeo vão para a categoria deles.
Qualquer outro binário (programas, `.bin`, RAR, 7z, bancos de dados, CAD, arquivo com nome de um tipo e conteúdo de outro) vai para **Indeterminados**: não passa pela IA e fica fora da busca e da lista geral. Lá dá para excluir um a um ou todos. Se confiar em um, use Editar e escolha outra categoria.

## API para outros sistemas

Na tela **API**, crie um sistema, escolha as categorias que ele pode pesquisar e copie o token (aparece uma vez só). É só leitura.

```sh
curl -H "Authorization: Bearer bib_SEU_TOKEN" "http://SEU-SERVIDOR:9180/api/v1/buscar?q=timeout+do+campo+39"
```

| Rota (GET) | Para quê |
|---|---|
| `/api/v1` | O que o token pode ver |
| `/api/v1/categorias` | Categorias liberadas |
| `/api/v1/buscar` | `q` (palavras ou pergunta), `categoria`, `de`, `ate`, `limite` (até 50), `pagina`, `trechos` (até 5 por documento), `modo=todas` (não aceita achar só parte das palavras) |
| `/api/v1/documentos/ID` | Dados de um documento |
| `/api/v1/documentos/ID/texto` | Texto em partes: `inicio`, `tamanho`; siga pelo `proximo` |
| `/api/v1/documentos/ID/arquivo` | O original, se o token puder baixar |
| `/api/v1/mudancas` | O que entrou, mudou ou saiu. Guarde o `cursor` e mande em `desde` na próxima vez. `retirados` = apague a sua cópia |

- **Sigilo:** documento marcado como sigiloso, de categoria sigilosa ou com sinal de dado pessoal no texto (CPF, senha, agência, paciente...) não aparece, a não ser que você ligue "Incluir sigilosos" no token. Para alarme falso, edite o documento e marque "Pode aparecer na API".
- Lixeira, fila e Indeterminados nunca aparecem. Um documento não liberado responde 404, como se não existisse.
- Limite de 120 pedidos por minuto por token. Erros vêm como `{"erro": "..."}`.
- **K-ia:** a partir da 6.7.75, cole o endereço e o token na aba Aprendizado da K-ia.

## Pré-visualização

- **PDF e imagens:** as páginas aparecem na tela.
- **Word, PowerPoint, LibreOffice e RTF:** convertidos em páginas pelo LibreOffice, dentro do contêiner. As fontes Calibri, Cambria, Arial e Times são trocadas por equivalentes da mesma largura.
- **Código, scripts, configuração, log e `.txt`:** o conteúdo do arquivo, na hora, mesmo antes de sair da fila. Código tem número de linha e cores.
- **Excel (`.xls`, `.xlsx`) e `.ods`:** tabela com abas, até 1.000 linhas e 60 colunas por aba, com os valores como o Excel mostra. Sem cores, gráficos nem células mescladas.

A conversão é feita na primeira vez que alguém abre e fica guardada. Macros não rodam. Arquivo com senha não abre: aparece o texto que foi lido, se houver.

## Anterior e Próximo

Com um documento aberto, os botões (ou as setas ← → do teclado) passam para o vizinho **na mesma lista de onde você veio**: categoria, busca, "Para conferir" ou lista geral, com os filtros. O Voltar do navegador volta para a lista.

## Lista ou estante

Dois jeitos de ver a mesma coisa. A **Estante** é um móvel em 3D: cada categoria tem as suas prateleiras (até três na tela geral) e cada documento é um livro; áudio e vídeo são estojos. Clique na placa para ver a categoria inteira, ou num livro para abrir. O botão **Lista | Estante** troca, e o menu lembra a sua escolha.

**Arrastar e soltar:** leve um livro para outra prateleira, para uma categoria do menu, para Azkaban ou para a lixeira. Funciona também na lista, e com vários selecionados. No celular, segure o livro um instante e arraste. **Esc** cancela. Categoria tem Desfazer; lixeira e Azkaban pedem confirmação antes.

## Categorias propostas pela K-ia

Quando um documento não cabe em nenhuma categoria e iria para "Outros", a K-ia pode criar uma e pôr o documento nela. A categoria aparece como "A K-ia propõe" até você decidir, na tela dela ou em **Categorias**:

- **Aprovar**, ou **Mudar e aprovar** para trocar nome, cor e palavras.
- **Juntar com…** leva os documentos para uma que já existe.
- **Recusar** devolve os documentos para "Outros", e a K-ia não propõe esse nome de novo.

No máximo 12 esperam ao mesmo tempo. Vale para documentos novos; para os antigos, use "Classificar “Outros” de novo". Desliga em **Configurações → K-ia**.

## Azkaban

A prateleira trancada, com senha própria. Quem está na Biblioteca pode **mandar** livros para lá; ver nomes, ler, baixar, tirar ou apagar, só com a senha de Azkaban.

- **É criptografia, não só uma tela com senha.** Cada arquivo e os dados dele (nome, resumo, texto) ficam em AES-256-GCM. A chave que abre fica protegida pela senha (scrypt), e a senha não é guardada. Sem ela não se abre nem com acesso ao disco, ao NAS ou ao backup.
- **Esqueceu a senha, perdeu os livros.** Não existe recuperação. Guarde num gerenciador de senhas.
- **Mandar um documento da Biblioteca** apaga o arquivo comum, o texto da busca, as prévias e a cópia do catálogo feita para o backup. Ele também sai da API.
- **Enviar direto** (na tela de Azkaban, ou arrastando para ela) é o mais seguro: o arquivo é trancado enquanto chega e não passa pela leitura nem pela K-ia.
- Aberta, vale só para aquele navegador e tranca após 10 minutos sem uso. As prévias são feitas na memória, sem gravar em disco. Arquivos muito grandes (centenas de MB) só dão para baixar; áudio e vídeo tocam em qualquer tamanho.
- **Tirar de Azkaban** devolve o documento à Biblioteca com os dados de antes, marcado como sigiloso.
- **O que não dá para desfazer:** documento que já estava na Biblioteca continua nos backups antigos do Google Drive (criptografados com a senha do backup) até eles vencerem, e em instantâneos do NAS, se houver. O arquivo original no seu computador também continua lá.
- Durante a leitura, com a porta aberta, a chave fica na memória do servidor: quem controla a máquina nesse momento consegue pegá-la.

## Mover vários de uma vez

Em qualquer lista, marque os documentos (Shift marca o intervalo; também dá para selecionar todos, inclusive os das outras páginas), escolha a categoria e clique em **Mover**. Aparece um **Desfazer** por alguns segundos. O que você move conta como classificado à mão: uma nova análise não tira dali. No fim da lista estão **Azkaban** (só sai com a senha dela) e **Lixeira**: esta pede confirmação e também pode ser desfeita.

## Excluir e desfazer

Toda exclusão pede confirmação e mostra **Desfazer** por 15 segundos, inclusive "Apagar de vez", "Limpar a lixeira" e "Excluir todos" dos Indeterminados: o arquivo só sai do disco 25 segundos depois. A lixeira se esvazia sozinha no prazo da aba Configurações.

## Andamento da fila

A tela **Na fila** mostra uma barra com quantos já foram, o que está sendo lido e o que a K-ia está analisando, há quanto tempo, e a previsão de término. Ler (OCR) e analisar andam ao mesmo tempo: um PDF grande não segura os outros.

Se a K-ia não responder, os documentos seguem com a classificação por palavras-chave e vão para **Esperando a K-ia**, com o motivo e o botão **Tentar agora**. Quando ela volta, são analisados sozinhos.

## Classificar de novo

O botão aparece na lista geral, em cada categoria e na tela Categorias, e a Biblioteca oferece isso ao criar uma categoria. O que você classificou à mão não muda. Se a K-ia estiver fora do ar, cada documento fica como estava até ela voltar.

## Pedidos e resultados de exames

A ligação é automática quando batem o nome do paciente, a data (resultado até 180 dias depois do pedido) e pelo menos um exame. Se faltar um desses, aparece como sugestão. Você pode ligar e desligar à mão, e isso não é desfeito.
Os nomes equivalentes são reconhecidos (glicemia = glicose, EAS = urina tipo 1).

## Backup

- [restic](https://restic.net) + [rclone](https://rclone.org): compactado (zstd), criptografado (AES-256) e só sobe o que mudou. No Drive não aparecem nem os nomes dos arquivos.
- Usa o seu próprio cliente do Google, porque o compartilhado do rclone está sendo desativado. O acesso é só ao que a Biblioteca criou (`drive.file`).
- Guarde o **kit de recuperação** fora da máquina. Sem a senha não há como abrir o backup.
- Restaurar numa máquina nova: `docker compose build` e `docker compose run --rm biblioteca python3 /app/restaurar.py`

## Limites

- **Letra de médico:** o OCR lê texto impresso. Receita escrita à mão costuma sair errada ou vazia: ela fica guardada e aparece em "Para conferir".
- Remédio, dose e valor vêm de OCR e IA: confira no original. Número que a IA escreveu e não está no texto lido vem com aviso.
- Áudio e vídeo são guardados e tocam na tela, mas não são transcritos.
- Pela Cloudflare, cada envio vai até 100 MB nos planos comuns. Maiores: pela rede de casa ou pela pasta de entrada.
- Publicou na internet? Ponha o Cloudflare Access na frente.

## Por que Python

O trabalho pesado já é feito por programas em C, C++ e Go: Tesseract (OCR), Poppler (PDF), SQLite (busca), restic e rclone. O Python só coordena. Reescrever essa parte em C não deixaria o OCR nem a IA mais rápidos, e ler arquivo de fora em C ou Assembly é mais arriscado.

## Testes

`KIA=/caminho/k-ia/app/app python3 testes/teste_biblioteca.py` (sobe o contêiner, uma K-ia de verdade, IAs e Google simulados).
