"""Original, curated Goethe-format practice tests for adult A1–B1 learners.

These items are independently authored practice material, not Goethe exam papers.
The structure and reference timings follow the public Goethe adult exam pages.
"""
from copy import deepcopy

FORMAT_VERSION = "goethe-adult-reference-2025-09"

_SPECS = [
    {
        "level": "A1", "number": 1, "theme": "A morning at the café",
        "passage": "Mila wohnt in Bonn. Am Samstag geht sie um neun Uhr in ein Café am Markt. Sie bestellt einen Tee und ein Brötchen. Um zehn Uhr trifft sie ihre Freundin Lea. Danach fahren die beiden mit dem Bus zum Bahnhof.",
        "read": [("Wann geht Mila ins Café?", ["Am Samstag um neun Uhr", "Am Sonntag um zehn Uhr", "Am Samstag um elf Uhr"], "Am Samstag um neun Uhr", "The passage says she goes on Saturday at nine."), ("Was bestellt Mila?", ["Kaffee und Kuchen", "Tee und ein Brötchen", "Wasser und Salat"], "Tee und ein Brötchen", "Mila orders tea and a bread roll."), ("Wohin fahren die Freundinnen danach?", ["Zum Bahnhof", "Zum Markt", "Zur Schule"], "Zum Bahnhof", "They take the bus to the station.")],
        "audio": "Frau: Guten Morgen. Wann fährt der Bus nach Köln? Mann: Um zehn Uhr zwanzig, von Gleis drei. Frau: Danke. Kann ich die Fahrkarte hier kaufen? Mann: Ja, am Automaten neben dem Eingang.",
        "listen": [("Wann fährt der Bus?", ["Um zehn Uhr", "Um zehn Uhr zwanzig", "Um drei Uhr"], "Um zehn Uhr zwanzig", "The man says 10:20."), ("Von welchem Gleis fährt er?", ["Gleis zwei", "Gleis drei", "Gleis vier"], "Gleis drei", "The platform is number three."), ("Wo ist der Fahrkartenautomat?", ["Neben dem Eingang", "Im Bus", "Am Gleis fünf"], "Neben dem Eingang", "The machine is beside the entrance.")],
        "write": "Du möchtest Lea am Samstag treffen. Schreibe ihr eine kurze Nachricht. Sage: wann du Zeit hast, wo ihr euch trefft und was ihr zusammen machen möchtet.",
        "write_min": 20, "speak": "Stelle dich vor: Name, Herkunft, Wohnort, Sprachen und ein Hobby. Frage anschließend eine andere Person nach ihrem Wohnort und Hobby. Bitte deinen Gesprächspartner höflich um einen Stift.",
    },
    {
        "level": "A1", "number": 2, "theme": "At the doctor",
        "passage": "Jonas ist heute krank. Er hat Husten und bleibt zu Hause. Um elf Uhr ruft er seine Ärztin an. Die Praxis ist in der Gartenstraße 8. Am Nachmittag bringt seine Nachbarin eine Suppe und zwei Äpfel.",
        "read": [("Warum bleibt Jonas zu Hause?", ["Er ist krank.", "Er arbeitet im Garten.", "Er besucht seine Ärztin."], "Er ist krank.", "He is ill and has a cough."), ("Wann ruft er in der Praxis an?", ["Um acht Uhr", "Um elf Uhr", "Am Nachmittag"], "Um elf Uhr", "He calls at eleven."), ("Aussage: Die Nachbarin bringt Jonas eine Suppe und zwei Äpfel. Ist das richtig?", ["Richtig", "Falsch"], "Richtig", "The passage says she brings soup and two apples.", "true_false")],
        "audio": "Ansage: Die Praxis Dr. Weber ist heute ab acht Uhr geöffnet. Am Mittwoch schließen wir schon um zwölf Uhr. Bitte bringen Sie Ihre Versichertenkarte mit. Termine können Sie telefonisch unter 030 555 12 vereinbaren.",
        "listen": [("Wann schließt die Praxis am Mittwoch?", ["Um zehn Uhr", "Um zwölf Uhr", "Um achtzehn Uhr"], "Um zwölf Uhr", "The announcement says 12:00."), ("Was sollen Patienten mitbringen?", ["Einen Brief", "Die Versichertenkarte", "Ein Rezept"], "Die Versichertenkarte", "Patients should bring their insurance card."), ("Wie kann man einen Termin machen?", ["Per Telefon", "Nur per E-Mail", "Im Krankenhaus"], "Per Telefon", "The announcement gives a phone number.")],
        "write": "Du kannst heute nicht zum Deutschkurs kommen. Schreibe deinem Lehrer eine kurze Nachricht. Entschuldige dich, nenne einen Grund und frage nach den Hausaufgaben.",
        "write_min": 20, "speak": "Nenne drei Dinge, die du am Wochenende machst. Stelle deinem Partner einfache Fragen zu seiner Familie. Bitte deinen Partner, das Fenster zu öffnen.",
    },
    {
        "level": "A1", "number": 3, "theme": "A new apartment",
        "passage": "Nora zieht am ersten Mai um. Ihre neue Wohnung hat zwei Zimmer und einen Balkon. Sie wohnt jetzt in der Lindenstraße 14. Ihr Bruder hilft am Samstag. Nora kauft Getränke und Pizza für alle Helfer.",
        "read": [("Wann zieht Nora um?", ["Am ersten Mai", "Am vierzehnten Mai", "Am Samstag im Juni"], "Am ersten Mai", "The move is on the first of May."), ("Wie viele Zimmer hat die Wohnung?", ["Ein Zimmer", "Zwei Zimmer", "Drei Zimmer"], "Zwei Zimmer", "The apartment has two rooms."), ("Ordne die Information zu: Was kauft Nora für die Helfer?", ["Kaffee und Kuchen", "Getränke und Pizza", "Brot und Käse"], "Getränke und Pizza", "She buys drinks and pizza.", "matching")],
        "audio": "Mann: Entschuldigung, wo ist die Post? Frau: Gehen Sie geradeaus bis zur Ampel und dann links. Die Post ist neben der Apotheke. Mann: Ist sie heute noch geöffnet? Frau: Ja, bis achtzehn Uhr.",
        "listen": [("Wohin möchte der Mann?", ["Zur Post", "Zur Apotheke", "Zum Bahnhof"], "Zur Post", "He asks for the post office."), ("Wo liegt die Post?", ["Neben der Apotheke", "Hinter dem Bahnhof", "Am Markt"], "Neben der Apotheke", "It is next to the pharmacy."), ("Bis wann ist sie geöffnet?", ["Bis sechzehn Uhr", "Bis achtzehn Uhr", "Bis zwanzig Uhr"], "Bis achtzehn Uhr", "It closes at 18:00.")],
        "write": "Schreibe eine Einladung an einen Freund. Nenne den Tag, die Uhrzeit, deine Adresse und was ihr feiern möchtet.",
        "write_min": 20, "speak": "Stelle dich kurz vor und buchstabiere deinen Nachnamen. Frage nach dem Preis eines Getränks. Bitte deinen Partner, langsam zu sprechen.",
    },
    {
        "level": "A2", "number": 1, "theme": "A weekend trip",
        "passage": "Letzten Samstag wollten Jana und Amir nach Heidelberg fahren. Ihr Zug hatte zwanzig Minuten Verspätung, deshalb verpassten sie die Führung im Schloss. Sie gingen zuerst in ein kleines Restaurant und probierten regionale Kartoffelsuppe. Am Nachmittag besuchten sie das Schloss allein. Jana fand besonders den Blick auf den Neckar schön. Auf dem Rückweg planten sie einen Ausflug mit dem Fahrrad.",
        "read": [("Warum verpassten sie die Führung?", ["Der Zug war verspätet.", "Das Schloss war geschlossen.", "Sie fanden das Restaurant nicht."], "Der Zug war verspätet.", "The train delay caused them to miss the tour."), ("Was aßen sie?", ["Kartoffelsuppe", "Apfelkuchen", "Fisch"], "Kartoffelsuppe", "They tried a regional potato soup."), ("Was möchte Jana beim nächsten Ausflug machen?", ["Rad fahren", "Ein Museum besuchen", "Mit dem Schiff fahren"], "Rad fahren", "They plan a cycling trip.")],
        "audio": "Durchsage: Wegen einer Störung fahren die Züge nach Mainz heute von Gleis sechs. Der Zug um 14 Uhr 10 hält zusätzlich in Wiesbaden. Reisende nach Frankfurt benutzen bitte den Regionalzug um 14 Uhr 25. Fahrräder können heute nicht mitgenommen werden.",
        "listen": [("Von welchem Gleis fahren die Züge nach Mainz?", ["Gleis vier", "Gleis sechs", "Gleis zehn"], "Gleis sechs", "The announcement changes the platform to six."), ("Wo hält der Zug um 14:10 zusätzlich?", ["In Darmstadt", "In Wiesbaden", "In Köln"], "In Wiesbaden", "Wiesbaden is the extra stop."), ("Was ist heute nicht möglich?", ["Mit dem Fahrrad zu reisen", "Nach Frankfurt zu fahren", "Ein Ticket zu kaufen"], "Mit dem Fahrrad zu reisen", "Bicycles cannot be taken today.")],
        "write": "Du hast am Wochenende einen Ausflug gemacht. Schreibe deiner Freundin eine E-Mail: wohin du gefahren bist, was du dort gemacht hast und was dir besonders gefallen hat.",
        "write_min": 50, "speak": "Erzähle von einem Ausflug oder Urlaub. Beantworte Fragen zu Verkehrsmittel, Begleitung und Aktivitäten. Plant danach gemeinsam einen Tagesausflug und einigt euch auf Zeit und Treffpunkt.",
    },
    {
        "level": "A2", "number": 2, "theme": "Finding a room",
        "passage": "Murat sucht ein Zimmer in Leipzig, weil er dort ab Oktober eine Ausbildung beginnt. In einer Anzeige findet er ein möbliertes Zimmer in einer Wohngemeinschaft. Die Miete beträgt 420 Euro inklusive Internet, aber Strom kommt extra dazu. Er schreibt der Vermieterin und fragt, ob ein Fahrradkeller vorhanden ist. Am Freitag darf er das Zimmer besichtigen.",
        "read": [("Warum sucht Murat ein Zimmer?", ["Er beginnt eine Ausbildung.", "Er möchte ein Hotel eröffnen.", "Er besucht seine Familie."], "Er beginnt eine Ausbildung.", "His training begins in October."), ("Was ist nicht in der Miete enthalten?", ["Internet", "Strom", "Möbel"], "Strom", "Electricity is charged separately."), ("Was muss Murat noch fragen? Ergänze: Gibt es einen ____ für Fahrräder?", [], "Fahrradkeller", "Murat asks whether a bicycle cellar is available.", "fill_blank")],
        "audio": "Vermieterin: Guten Tag, Sie hatten wegen des Zimmers angerufen. Es ist noch frei. Die Wohnung liegt fünf Minuten von der Straßenbahn entfernt. Die Küche teilen Sie mit zwei anderen Personen. Eine Waschmaschine gibt es im Keller, aber keinen Parkplatz. Möchten Sie am Donnerstag besichtigen?",
        "listen": [("Wie weit ist die Wohnung von der Straßenbahn entfernt?", ["Fünf Minuten", "Zehn Minuten", "Fünfzehn Minuten"], "Fünf Minuten", "It is a five-minute walk."), ("Mit wie vielen Personen teilt man die Küche?", ["Mit einer", "Mit zwei", "Mit drei"], "Mit zwei", "There are two other people."), ("Was gibt es nicht?", ["Eine Waschmaschine", "Einen Parkplatz", "Eine Küche"], "Einen Parkplatz", "The apartment has no parking space.")],
        "write": "Du möchtest ein Zimmer mieten. Schreibe der Vermieterin: stelle dich kurz vor, frage nach der Besichtigung und bitte um Informationen zu Nebenkosten und Verkehr.",
        "write_min": 50, "speak": "Beschreibe deine Wohnung oder dein Zimmer. Frage deinen Partner nach seiner Wohnsituation. Plant zusammen eine kleine Einweihungsfeier und vereinbart, wer etwas mitbringt.",
    },
    {
        "level": "A2", "number": 3, "theme": "A community course",
        "passage": "Das Stadtteilzentrum bietet ab nächster Woche einen Kochkurs an. Er findet dienstags von 18 bis 20 Uhr statt und dauert sechs Wochen. Die Teilnehmer kochen Gerichte aus verschiedenen Ländern. Zutaten sind im Preis von 48 Euro enthalten. Wer sich bis Freitag anmeldet, bekommt ein kostenloses Rezeptheft. Der Kurs ist für Anfänger geeignet.",
        "read": [("An welchem Tag ist der Kurs?", ["Dienstag", "Donnerstag", "Freitag"], "Dienstag", "The course takes place on Tuesdays."), ("Wie lange dauert der Kurs?", ["Drei Wochen", "Sechs Wochen", "Acht Wochen"], "Sechs Wochen", "It lasts six weeks."), ("Was bekommen frühe Anmeldungen gratis?", ["Eine Schürze", "Ein Rezeptheft", "Ein Abendessen"], "Ein Rezeptheft", "Early registration includes a recipe booklet.")],
        "audio": "Radio: Im Bürgerhaus beginnt am kommenden Montag ein Fotokurs für Anfänger. Die Treffen sind immer montags um halb sieben. Bitte bringen Sie Ihre eigene Kamera mit. Die Anmeldung kostet 35 Euro. Weitere Informationen finden Sie auf der Internetseite der Stadt.",
        "listen": [("Für wen ist der Fotokurs?", ["Für Anfänger", "Für Kinder", "Für Berufsfotografen"], "Für Anfänger", "The course is for beginners."), ("Wann treffen sich die Teilnehmer?", ["Montags um 18:30", "Dienstags um 19:00", "Freitags um 17:30"], "Montags um 18:30", "Half past six on Mondays."), ("Was müssen die Teilnehmer mitbringen?", ["Eine eigene Kamera", "Ein Stativ vom Zentrum", "Ein Smartphone"], "Eine eigene Kamera", "They must bring their own camera.")],
        "write": "Schreibe an das Stadtteilzentrum. Du möchtest am Kochkurs teilnehmen. Frage, ob noch Plätze frei sind, was du mitbringen sollst und wie du bezahlen kannst.",
        "write_min": 50, "speak": "Sprich über einen Kurs, den du gern besuchen würdest. Frage nach Interessen und Erfahrungen deines Partners. Plant gemeinsam einen Kursbesuch: Tag, Kosten und Anreise.",
    },
    {
        "level": "B1", "number": 1, "theme": "Flexible work",
        "passage": "Immer mehr Unternehmen erlauben ihren Beschäftigten, teilweise von zu Hause zu arbeiten. Viele schätzen die gewonnene Zeit, weil der tägliche Arbeitsweg wegfällt. Gleichzeitig berichten Teams, dass spontane Gespräche seltener werden und neue Kolleginnen langsamer Anschluss finden. Eine Untersuchung der Hochschule Bremen zeigt: Entscheidend ist nicht der Ort, sondern eine klare Vereinbarung. Teams mit festen gemeinsamen Präsenztagen fühlen sich besser informiert. Fachleute empfehlen deshalb, Aufgaben und Kommunikation bewusst zu planen, statt Präsenz oder Homeoffice pauschal vorzuschreiben.",
        "read": [("Welchen Vorteil nennen viele Beschäftigte?", ["Weniger Arbeitsweg", "Mehr Dienstreisen", "Kürzere Urlaubstage"], "Weniger Arbeitsweg", "Working from home removes the commute."), ("Welche Schwierigkeit wird beschrieben?", ["Neue Kolleginnen finden langsamer Anschluss.", "Die Technik funktioniert nie.", "Es gibt zu viele Büros."], "Neue Kolleginnen finden langsamer Anschluss.", "The passage notes slower integration of new colleagues."), ("Was empfehlen die Fachleute?", ["Homeoffice immer vorzuschreiben", "Aufgaben und Kommunikation zu planen", "Alle Gespräche online zu führen"], "Aufgaben und Kommunikation zu planen", "Planning matters more than a blanket location rule.")],
        "audio": "Moderatorin: Die Stadt möchte mehr Menschen zum Radfahren bewegen. Dafür sollen zwei Straßen im Zentrum zu einer Fahrradzone werden. Geschäftsleute befürchten weniger Kundschaft, während Anwohner auf weniger Lärm hoffen. Die Entscheidung fällt erst nach einer dreimonatigen Testphase. In dieser Zeit zählt die Stadt Verkehr und befragt die Geschäfte. Eine endgültige Entscheidung ist für den Herbst angekündigt.",
        "listen": [("Was plant die Stadt?", ["Zwei Straßen als Fahrradzone", "Eine neue U-Bahn-Linie", "Ein Parkhaus am Bahnhof"], "Zwei Straßen als Fahrradzone", "The plan is a cycling zone on two streets."), ("Was befürchten Geschäftsleute?", ["Weniger Kundschaft", "Mehr Lieferdienste", "Längere Öffnungszeiten"], "Weniger Kundschaft", "They worry customers may decrease."), ("Wann wird endgültig entschieden?", ["Im Frühling", "Im Herbst", "Nach einem Jahr"], "Im Herbst", "The final decision is expected in autumn.")],
        "write": "In einem Onlineforum wird diskutiert, ob Beschäftigte regelmäßig im Homeoffice arbeiten sollten. Schreibe einen Beitrag: beschreibe deine Erfahrung oder Meinung, nenne Gründe und schlage eine faire Regelung vor.",
        "write_min": 100, "speak": "Plane mit deinem Partner eine gemeinsame Informationsveranstaltung für neue Kolleginnen und Kollegen. Besprecht Ort, Zeit, Themen und Aufgaben. Präsentiere anschließend deine Meinung dazu, wie Teams hybrid gut zusammenarbeiten können.",
    },
    {
        "level": "B1", "number": 2, "theme": "A neighbourhood garden",
        "passage": "Ein brachliegendes Grundstück in Freiburg wird seit einem Jahr von einer Nachbarschaftsinitiative als Garten genutzt. Die Mitglieder bauen Gemüse an und bieten samstags Workshops für Kinder an. Anfangs gab es Streit darüber, wer Werkzeuge kaufen und die Beete pflegen sollte. Inzwischen organisiert ein wechselndes Team die Arbeit, und die Kosten werden transparent auf einer Tafel dokumentiert. Die Initiative möchte nun auch eine Regenwasseranlage installieren. Dafür braucht sie eine Genehmigung und weitere freiwillige Helfer. Das Projekt zeigt, dass gemeinschaftliche Ideen funktionieren können, wenn Zuständigkeiten klar verteilt sind.",
        "read": [("Wofür wird das Grundstück genutzt?", ["Als Nachbarschaftsgarten", "Als Parkplatz", "Als Spielzeugladen"], "Als Nachbarschaftsgarten", "The initiative turned it into a shared garden."), ("Was half gegen den Streit?", ["Ein wechselndes Team und transparente Kosten", "Ein professioneller Gärtner", "Die Schließung am Samstag"], "Ein wechselndes Team und transparente Kosten", "Shared responsibility and transparency helped."), ("Was braucht das Projekt als Nächstes?", ["Eine Genehmigung und Helfer", "Einen größeren Parkplatz", "Ein neues Grundstück"], "Eine Genehmigung und Helfer", "The water system needs approval and volunteers.")],
        "audio": "Reporter: Die Bibliothek am Ring verlängert ab Juni ihre Öffnungszeiten. Sie bleibt dann montags bis donnerstags bis 20 Uhr geöffnet. Grund ist eine Umfrage, in der sich viele Berufstätige längere Abendzeiten gewünscht haben. Sonntags bleibt die Bibliothek weiterhin geschlossen. Während der Prüfungszeit gibt es zusätzlich einen Lernraum im Erdgeschoss. Die neue Regelung wird zunächst sechs Monate getestet.",
        "listen": [("Warum werden die Öffnungszeiten verlängert?", ["Viele Berufstätige wünschten längere Abendzeiten.", "Die Bibliothek zieht um.", "Es gibt mehr Personal am Sonntag."], "Viele Berufstätige wünschten längere Abendzeiten.", "The change responds to a survey."), ("Was bleibt unverändert?", ["Sonntags geschlossen", "Montags bis 16 Uhr", "Der Lernraum im Keller"], "Sonntags geschlossen", "Sunday closure remains."), ("Wie lange dauert der Test?", ["Drei Monate", "Sechs Monate", "Ein Jahr"], "Sechs Monate", "The trial lasts six months.")],
        "write": "Sie haben an einem Nachbarschaftsprojekt teilgenommen. Schreiben Sie einer Freundin: erklären Sie das Projekt, berichten Sie von einem Problem und beschreiben Sie, was Sie künftig verbessern würden.",
        "write_min": 100, "speak": "Planen Sie gemeinsam einen Aktionstag in Ihrer Nachbarschaft. Entscheiden Sie über Aktivitäten, Material, Werbung und Aufgaben. Halten Sie danach eine kurze Präsentation: Warum sind gemeinschaftliche Projekte sinnvoll? Nennen Sie Beispiele und begründen Sie Ihre Meinung.",
    },
    {
        "level": "B1", "number": 3, "theme": "Learning beyond the classroom",
        "passage": "Viele Erwachsene lernen eine Sprache heute zusätzlich mit Podcasts und Apps. Das ist praktisch, weil kurze Einheiten in den Alltag passen. Eine App kann jedoch kaum ein echtes Gespräch ersetzen: Lernende müssen spontan reagieren, nachfragen und Missverständnisse klären. Die Volkshochschule Köln kombiniert deshalb digitale Übungen mit wöchentlichen Gesprächsrunden. Laut Kursleitung steigen dadurch sowohl die Teilnahme als auch das Selbstvertrauen. Einige Teilnehmende wünschen sich mehr individuelle Rückmeldung. Für den nächsten Kurs plant die Schule daher kurze Beratungstermine, ohne die gemeinsamen Treffen zu reduzieren.",
        "read": [("Warum nutzen viele Erwachsene Apps?", ["Kurze Einheiten passen in den Alltag.", "Apps ersetzen jede Prüfung.", "Sie bieten immer persönliche Beratung."], "Kurze Einheiten passen in den Alltag.", "Apps fit conveniently into daily routines."), ("Was kann eine App laut Text nur schwer ersetzen?", ["Ein echtes Gespräch", "Eine Grammatikübung", "Einen Stundenplan"], "Ein echtes Gespräch", "Spontaneous interaction needs real conversation."), ("Was plant die Schule zusätzlich?", ["Kurze Beratungstermine", "Weniger Gesprächsrunden", "Eine neue App"], "Kurze Beratungstermine", "They will offer brief consultations.")],
        "audio": "Interview: Das Museum öffnet ab nächstem Monat jeden ersten Donnerstag bis 21 Uhr. Der späte Eintritt kostet genauso viel wie tagsüber. Um 19 Uhr beginnt eine kostenlose Führung durch die neue Ausstellung. Eine Anmeldung ist nicht nötig, aber die Gruppe ist auf 20 Personen begrenzt. Das Café schließt an diesen Abenden bereits um 20 Uhr. Weitere Termine werden im Internet veröffentlicht.",
        "listen": [("Wann ist das Museum länger geöffnet?", ["Jeden ersten Donnerstag", "Jeden Freitag", "Jeden letzten Sonntag"], "Jeden ersten Donnerstag", "It is the first Thursday of each month."), ("Was beginnt um 19 Uhr?", ["Eine kostenlose Führung", "Ein Film", "Ein Konzert"], "Eine kostenlose Führung", "The tour is free."), ("Wann schließt das Café?", ["Um 19 Uhr", "Um 20 Uhr", "Um 21 Uhr"], "Um 20 Uhr", "The café closes at 20:00.")],
        "write": "Ein Sprachkurs bietet künftig nur noch digitale Aufgaben an. Schreiben Sie an die Kursleitung: erklären Sie Ihre Meinung, nennen Sie einen Vorteil und einen Nachteil und machen Sie einen konkreten Vorschlag.",
        "write_min": 100, "speak": "Planen Sie mit Ihrem Partner einen Lernabend für den Kurs. Einigen Sie sich auf Ort, Material, Zeit und Aufgaben. Präsentieren Sie danach Ihre Meinung: Welche Rolle sollten digitale Medien beim Sprachenlernen spielen? Begründen Sie Ihre Antwort.",
    },
]


def _questions(test_id, module_key, specs):
    points = [8, 8, 9]
    return [
        {
            "id": f"{test_id}-{module_key}-q{index + 1}",
            "type": item[4] if len(item) > 4 else "multiple_choice",
            "prompt": prompt,
            "options": list(options),
            "correct_answer": answer,
            "explanation_en": explanation,
            "points": points[index],
        }
        for index, item in enumerate(specs)
        for prompt, options, answer, explanation in [item[:4]]
    ]


def _build(spec):
    level, number = spec["level"], spec["number"]
    test_id = f"goethe-{level.lower()}-{number:02d}"
    durations = {"A1": {"hoeren": 20, "lesen": 25, "schreiben": 20, "sprechen": 15},
                 "A2": {"hoeren": 30, "lesen": 30, "schreiben": 30, "sprechen": 15},
                 "B1": {"hoeren": 40, "lesen": 65, "schreiben": 60, "sprechen": 15}}
    d = durations[level]
    return {
        "test_id": test_id, "level": level, "test_number": number,
        "title": f"Goethe-format {level} Mock Test {number}", "theme": spec["theme"],
        "description": f"An original adult {level} practice test about {spec['theme'].lower()}.",
        "format_version": FORMAT_VERSION, "content_version": 1,
        "module_order": (["hoeren", "lesen", "schreiben", "sprechen"] if level == "A1" else (["lesen", "schreiben", "hoeren", "sprechen"] if level == "A2" else ["lesen", "hoeren", "schreiben", "sprechen"])),
        "generation_source": "curated_original_seed", "status": "published",
        "is_premium": False, "total_score": 100,
        "duration_minutes": sum(d.values()),
        "modules": {
            "hoeren": {"title": "Hören", "duration_minutes": d["hoeren"], "tasks": [{
                "task_id": f"{test_id}-h1", "type": "announcement_or_dialogue",
                "instructions": "Listen to the original German recording twice, then answer each question.",
                "audio_script": spec["audio"], "audio_language": "de-DE",
                "questions": _questions(test_id, "h", spec["listen"]),
            }]},
            "lesen": {"title": "Lesen", "duration_minutes": d["lesen"], "tasks": [{
                "task_id": f"{test_id}-l1", "type": "everyday_text" if level != "B1" else "informational_article",
                "instructions": "Read the text and choose the best answer for each question.",
                "source_text": spec["passage"], "questions": _questions(test_id, "l", spec["read"]),
            }]},
            "schreiben": {"title": "Schreiben", "duration_minutes": d["schreiben"], "tasks": [{
                "task_id": f"{test_id}-w1", "type": "message" if level != "B1" else "forum_post_or_email",
                "instructions": spec["write"], "minimum_words": spec["write_min"],
                "maximum_words": 120 if level == "A1" else (180 if level == "A2" else 250),
                "points": 25,
                "rubric": ["task_completion", "grammar", "vocabulary", "coherence", "tone_and_spelling"],
            }]},
            "sprechen": {"title": "Sprechen", "duration_minutes": d["sprechen"], "tasks": [{
                "task_id": f"{test_id}-s1", "type": "introduction_questions_requests" if level == "A1" else ("everyday_conversation_and_planning" if level == "A2" else "planning_presentation_opinion"),
                "instructions": spec["speak"], "preparation_seconds": 60 if level == "B1" else 30,
                "points": 25,
                "rubric": ["task_completion", "fluency", "grammar", "vocabulary", "pronunciation_and_interaction"],
            }]},
        },
        "created_at": None, "updated_at": None, "published_at": None,
    }


INITIAL_GOETHE_TESTS = [_build(spec) for spec in _SPECS]


def get_initial_goethe_tests():
    return deepcopy(INITIAL_GOETHE_TESTS)
