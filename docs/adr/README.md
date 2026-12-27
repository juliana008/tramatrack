# Decisões de arquitetura (ADRs)

Cópia dos ADRs aprovados no documento do projeto:

- ADR 001: camadas com portas e adaptadores.
- ADR 002: SQLite na pasta de dados do usuário e cópia local dos gráficos, fora do repositório.
- ADR 003: gráfico em vetores compactos; cada marcação como evento.
- ADR 004: sem base de cores Anchor ou DMC no repositório, que é público. Os dados
  dos catálogos entram só no instalador, gerado no computador da autora
  (`--catalog` em `scripts/build_installer.py`), e nunca em commits, issues ou
  testes. O app instalado já mostra as linhas; um catálogo importado pela própria
  pessoa continua possível e substitui o da mesma marca. Sem os catálogos, o app
  compila e funciona, e a pessoa importa o seu. Antes de publicar o v0.1.0 (#69),
  decidir de novo se o instalador público leva as listas. (Atualizado na #182.)
- ADR 005: PyInstaller em modo pasta com instalador; AppImage no Ubuntu depois do MVP.
