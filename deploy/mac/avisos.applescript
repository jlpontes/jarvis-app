-- Mini-app "Jarvis": mostra um aviso na tela. O make install compila este arquivo.
--
-- Existe para o aviso sair em nome do Jarvis. Com `osascript` ele sairia em nome do Editor de
-- Script, e clicar abriria esse programa.
--
-- Com título e texto como argumentos: mostra o aviso. Sem argumentos (a pessoa clicou no aviso ou
-- abriu o app): abre o Jarvis no navegador. Os textos nunca viram código.
use framework "Foundation"
use scripting additions

on run
	set args to (current application's NSProcessInfo's processInfo()'s arguments()) as list
	if (count of args) ≥ 3 then
		display notification (item 3 of args) with title (item 2 of args) sound name "Glass"
		delay 1 -- sair antes disso perde o aviso
	else
		open location "http://localhost:__PORTA__"
	end if
end run
