'use strict';
/* Local UI copy only. Learner text, model responses and saved notes are never
   translated by this layer. Original French nodes are retained for switching back. */
(() => {
  const en = {
    'Professeur indisponible · Consultez les préférences':'Teacher unavailable · Check Preferences',
    'Professeur occupé · Une réponse est en cours':'Teacher busy · A reply is in progress',
    'Occupé':'Busy','Diagnostic actualisé.':'Status refreshed.',
    'Préparation…':'Getting ready…','Sofia est prête.':'Sofia is ready.',
    'Installé · CPU':'Installed · CPU','Non installé':'Not installed',
    'SQLite · cet ordinateur':'SQLite · this computer',
    'Lire ensemble':'Story Time','LIRE ENSEMBLE':'STORY TIME',
    'Lire FR':'Read FR','Langue par défaut des corrections':'Default correction language',
    'Chaque correction propose toujours le texte et l’audio en français et en anglais.':'Every correction offers text and audio in both French and English.',
    'Préparation du résumé de la leçon…':'Preparing the lesson summary…',
    'Écoutez un exemple avant de choisir.':'Listen to a sample before choosing.','Écouter un exemple':'Listen to a sample',
    'Voix féminine · italien standard':'Female voice · Standard Italian',
    'Serena vous écoute…':'Serena is listening…','Serena prépare sa réponse…':'Serena is preparing her reply…',
    'Ancienne voix retirée : lecture avec votre professeur actuel.':'Original voice retired: replay uses your current teacher.',
    'Sofia utilise Paola. Serena utilise une voix féminine en italien standard, sans accent régional annoncé. Les anciennes voix Aurora et Leonardo ont été retirées. Les voix françaises et anglaises restent les mêmes.':'Sofia uses Paola. Serena uses a female Standard Italian voice, without a claimed regional accent. The old Aurora and Leonardo voices have been removed. French and English support voices stay the same.',
    'À votre écoute, pour apprendre à votre rythme.':'Here to listen and help you learn at your pace.',
    'Votre professeur':'Your teacher','Même conversation, trois voix italiennes.':'Same conversation, three Italian voices.',
    'Voix italienne familière · Paola':'Familiar Italian voice · Paola','Voix expressive · pauses marquées':'Expressive voice · emphatic pauses','Voix masculine · autre sonorité':'Male voice · a different sound','Voix à installer':'Voice not installed',
    'Autre voix :':'Another voice:','Même phrase, autre voix':'Same sentence, another voice','Réécouter':'Replay',
    '· votre professeur':'· your teacher',
    'Estimation du professeur pour cette phrase':'Teacher’s estimate for this sentence','· appréciation du professeur':'· teacher’s assessment',
    'Sens clair · appréciation du professeur':'Clear meaning · teacher’s assessment','Sens partiellement clair · appréciation du professeur':'Partly clear meaning · teacher’s assessment','À clarifier · appréciation du professeur':'Needs clarification · teacher’s assessment',
    'Attendez la fin de la réponse pour changer de professeur.':'Wait for the reply to finish before switching teachers.',
    'Le professeur change, la conversation continue.':'New teacher, same conversation.',
    'Aurora vous écoute…':'Aurora is listening…','Leonardo vous écoute…':'Leonardo is listening…',
    'Aurora prépare sa réponse…':'Aurora is preparing her reply…','Leonardo prépare sa réponse…':'Leonardo is preparing his reply…',
    'À propos des voix':'About the voices',
    'Trois voix italiennes distinctes. Leur région n’est pas certifiée : elles ne sont pas étiquetées romaine ou sicilienne. Les voix françaises et anglaises restent les mêmes.':'Three distinct Italian voices. Their regions are unverified, so they are not labelled Roman or Sicilian. French and English support voices stay the same.',
    'Les boutons « Autre voix » relisent exactement la même phrase sans changer votre professeur ni vos progrès.':'The “Another voice” buttons repeat exactly the same sentence without changing your teacher or progress.',
    'Le serveur local ne répond pas. Ouvrez Gem Teacher sur l’ordinateur et gardez-le allumé, sur le même Wi-Fi que votre téléphone.':'The local server is not responding. Open Gem Teacher on the computer and keep it awake, on the same Wi-Fi as your phone.',
    'Ouvrez Gem Teacher sur l’ordinateur, puis actualisez cette page.':'Open Gem Teacher on the computer, then refresh this page.',
    'Partage activé. Connectez l’ordinateur au Wi-Fi : l’adresse apparaîtra automatiquement en quelques secondes.':'Sharing is enabled. Connect the computer to Wi-Fi: its address will appear automatically within a few seconds.',
    'Gardez Gem Teacher ouvert sur l’ordinateur et celui-ci éveillé. L’adresse':'Keep Gem Teacher open on the computer and keep it awake. The address',
    'reste la même après un changement de routeur. Si elle ne fonctionne pas, utilisez l’adresse chiffrée actuelle ci-dessus. Évitez le Wi-Fi invité.':'stays the same after a router change. If it does not work, use the current numbered address above. Avoid guest Wi-Fi.',
    'Touchez pour écouter':'Tap to listen','Arrêter':'Stop','Sur mon téléphone':'On my phone','Même Wi-Fi, même professeur, mêmes profils.':'Same Wi-Fi, same teacher, same profiles.','Installez une fois le certificat local sur le téléphone pour parler avec Sofia.':'Install the local certificate once on your phone to speak with Sofia.','Adresse pour les conversations avec le microphone :':'Address for microphone conversations:','Un seul modèle est partagé. Les appareils de ce Wi-Fi peuvent accéder aux profils.':'One model is shared. Devices on this Wi-Fi can access the profiles.','Pour le micro sur téléphone, ouvrez l’adresse HTTPS après la configuration du certificat dans Préférences.':'For the phone microphone, open the HTTPS address after the certificate setup in Preferences.',
    'IT lent':'Slow IT','Écouter lentement en italien':'Listen slowly in Italian','Explication EN':'Explanation EN',
    'Changer de profil':'Switch profile','CHACUN SON PARCOURS':'A LEARNING PATH FOR EVERYONE','Qui apprend aujourd’hui ?':'Who’s learning today?','Chaque profil garde ses conversations, ses progrès, son carnet et ses préférences.':'Each profile keeps its own conversations, progress, notebook and preferences.','Profils sur cet ordinateur':'Profiles on this computer','Profil actuel':'Current profile','Renommer mon profil':'Rename my profile','Nom du profil':'Profile name','Enregistrer':'Save','Ajouter un profil':'Add a profile','Prénom ou surnom':'Name or nickname','Votre prénom':'Your name','Créer et commencer':'Create and start','Un nouveau parcours, à son rythme. Tout reste sur cet ordinateur.':'A fresh start, at their own pace. Everything stays on this computer.','Attendez la fin de la réponse pour changer de profil.':'Wait for the reply to finish before switching profiles.','Choisissez un nom de 1 à 40 caractères.':'Choose a name of 1 to 40 characters.','Ce profil est introuvable. Choisissez un autre profil.':'This profile could not be found. Choose another profile.','Choisissez le français ou l’anglais.':'Choose French or English.',
    'Langue d’appui':'Support language','Ma langue d’appui':'My support language','Français':'French','Français d’abord':'French first','Langue à apprendre':'Language to learn',
    'Mon parcours':'My learning path','Conversation':'Conversation','Le salon café':'Coffee room','Mon carnet':'My notebook','Mes progrès':'My progress','Mes préférences':'Preferences','Mon espace':'My space','Privé, sur cet ordinateur':'Private, on this computer',
    'MON ESPACE':'MY SPACE','MON PARCOURS':'MY LEARNING PATH','CONVERSATION':'CONVERSATION','LE SALON CAFÉ':'COFFEE ROOM','MON CARNET':'MY NOTEBOOK','MES PROGRÈS':'MY PROGRESS','MES PRÉFÉRENCES':'PREFERENCES',
    'LE MONDE COMMENCE PAR UN MOT':'THE WORLD STARTS WITH A WORD','Pas besoin d’être parfait.':'You don’t need to be perfect.','Il suffit de commencer.':'Just start.','Un mot après l’autre.':'One word at a time.','Navigation principale':'Main navigation','jour':'day','Jours consécutifs de pratique':'Consecutive practice days',
    'Un petit indice':'A little hint','Plus simple, s’il vous plaît':'Simpler, please','Voix ouverte':'Hands-free voice','Votre micro reste sur cet ordinateur':'Your microphone stays on this computer','Votre réponse':'Your reply','Écrivez… ou osez le dire à voix haute.':'Type… or try saying it aloud.','Envoyer':'Send',
    'Commencer un enregistrement':'Start recording','Terminer et envoyer l’enregistrement':'Finish and send recording','Cliquez pour parler, recliquez pour envoyer':'Click to speak, click again to send','Arrêter la voix et la réponse':'Stop speech and response','Autorisez le microphone pour commencer.':'Allow microphone access to begin.','Je vous écoute… parlez, puis faites une petite pause.':'Listening… speak, then pause briefly.','À vous ! Recliquez sur le micro pour envoyer.':'Your turn! Click the microphone again to send.','Vous pouvez continuer en écrivant.':'You can continue by typing.',
    'SOFIA · votre professeur':'SOFIA · your teacher','VOUS':'YOU','NOUVEAU SUJET':'NEW TOPIC','Écouter Sofia':'Listen to Sofia','Écouter cette phrase':'Listen to this sentence','Écouter FR':'Listen FR','Garder':'Save','Une remarque':'Feedback','Réessayer':'Try again','Traduction…':'Translating…','Un espace pour essayer. Les erreurs sont les bienvenues.':'A place to try. Mistakes are welcome.',
    'Très bien !':'Well done!','Presque !':'Almost!','Une piste pour progresser':'A way to improve','Reprenons doucement':'Let’s take it slowly','Un conseil de Sofia':'A tip from Sofia','Votre phrase':'Your phrase','À DIRE':'TRY SAYING','Retour sur votre phrase':'Feedback on your phrase','Estimation de Sofia pour cette phrase':'Sofia’s estimate for this phrase','Écouter la phrase corrigée':'Listen to the corrected sentence',
    'Sens clair · appréciation de Sofia':'Clear meaning · Sofia’s assessment','Sens partiellement clair · appréciation de Sofia':'Partly clear meaning · Sofia’s assessment','À clarifier · appréciation de Sofia':'Needs clarification · Sofia’s assessment',
    'Votre petite mission':'Your small mission','Valider et continuer':'Complete and keep chatting','Objectif validé':'Goal completed','Choisir un autre sujet':'Choose another topic','Leçon validée · bravissimo !':'Lesson completed · bravissimo!','Continuez avec Sofia, ou choisissez un autre sujet quand vous le souhaitez.':'Keep chatting with Sofia, or choose another topic whenever you like.',
    'À glisser dans votre carnet':'One for your notebook','Garder cette expression':'Save this expression','Un petit coup de pouce':'A little help','Cherchez vos mots tranquillement. Sofia vous aide, une idée à la fois.':'Take your time finding your words. Sofia helps, one idea at a time.','Une expression à retenir apparaîtra au fil de votre conversation.':'An expression to remember will appear as you chat.',
    'Le fil avec Sofia':'Picking up with Sofia','CE QUI PROGRESSE':'WHAT’S IMPROVING','À REPRENDRE ENSEMBLE':'TO REVISIT TOGETHER','Notes mises à jour au fil des échanges.':'Notes updated as you chat.','Pour la prochaine leçon':'For the next lesson',
    'UN CAFÉ, UNE IDÉE, UNE CONVERSATION':'A COFFEE, AN IDEA, A CONVERSATION','Installez-vous.':'Make yourself comfortable.','De quoi a-t-on envie de parler ?':'What shall we talk about?','Votre livre de maths, un film, une pensée du jour.':'Your maths book, a film, a thought from today.','Qu’avez-vous en tête ?':'What’s on your mind?','Vous pouvez présenter le sujet en français, en anglais ou en italien.':'You can introduce your topic in French, English or Italian.','Retrouver Sofia':'Join Sofia','Commençons simplement':'Let’s just start','Une petite étincelle ?':'Need a little inspiration?','SUIVEZ VOTRE CURIOSITÉ':'FOLLOW YOUR CURIOSITY',
    'Je lis un livre sur la théorie des groupes. J’aimerais parler de ce qui me fascine…':'I’m reading a book about group theory. I’d love to talk about what fascinates me…','La discussion vous appartient.':'The conversation is yours.','Changez de sujet quand vous voulez. Sofia échange avec vous, pose des questions et rebondit sur vos idées.':'Change topics whenever you like. Sofia chats with you, asks questions and follows your ideas.','Vos corrections, vos mots à garder et l’aide en français ou en anglais restent à portée de main.':'Corrections, words to save, and French or English help stay close at hand.','Les conversations et leurs notes sont sauvegardées pour la prochaine fois.':'Your conversations and notes are saved for next time.',
    'Le livre du moment':'The book you’re reading','Une idée, un personnage, une page qui vous reste.':'An idea, a character, a page that stays with you.','Maths & découvertes':'Maths & discoveries','Une démonstration, une intuition, une question.':'A proof, an intuition, a question.','Cinéma & culture':'Cinema & culture','Un film, un artiste, une œuvre qui vous parle.':'A film, an artist, a work that speaks to you.','La vie, tout simplement':'Everyday life','Ce qui vous amuse, vous étonne ou vous occupe.':'Whatever amuses, surprises or occupies you.',
    'À notre table':'At our table','Suivez vos idées. Une question, une anecdote, un changement de sujet : Sofia reste avec vous.':'Follow your ideas. A question, a story, a new subject: Sofia stays with you.','Au fil de vos envies':'Whatever’s on your mind','Changer de sujet':'Change topic','Les autres tables':'Other conversations','Nos dernières pauses':'Our recent coffee breaks','Reprendre':'Resume','Suivons une autre idée.':'Let’s follow another idea.','La même conversation, un nouveau sujet.':'The same conversation, a new topic.','De quoi voulez-vous parler ?':'What would you like to discuss?','Un autre livre, un souvenir, une question…':'Another book, a memory, a question…','Parlons-en':'Let’s talk about it',
    'Une pause au salon café ?':'A break in the coffee room?','Un livre, une idée, votre journée… parlons de ce qui vous intéresse.':'A book, an idea, your day… let’s talk about what interests you.','Votre chemin, à votre rythme':'Your path, at your pace','De petites conversations pour de grandes envies.':'Small conversations, big possibilities.','Un petit pas.':'One small step.','Une vraie':'A real','conversation.':'conversation.','Votre professeur s’adapte à vous.':'Your teacher adapts to you.','Parlez, essayez, et trouvez vos mots.':'Speak, try, and find your words.','C’est parti !':'Let’s begin!','Un peu chaque jour':'A little every day','XP aujourd’hui':'XP today','Objectif atteint. Bravissimo !':'Goal reached. Bravissimo!','Chaque échange vous fait avancer.':'Every exchange moves you forward.',
    'Les mots qui restent':'Words that stay with you','Un carnet à vous.':'A notebook of your own.','Vos découvertes méritent une place.':'Your discoveries deserve a place.','Gardez un mot, une phrase, une façon de dire. Retrouvez-les quand vous en avez besoin.':'Save a word, a sentence, a way of saying something. Find them when you need them.','Ouvrir mon carnet':'Open my notebook','Faites connaissance avec Sofia':'Meet Sofia','Patiente, curieuse et toujours partante pour une conversation.':'Patient, curious and always ready for a conversation.','Votre professeur personnel':'Your personal teacher','Un conseil tout simple':'A simple tip','Dites les mots à voix haute, même doucement. Ils deviennent un peu plus les vôtres.':'Say the words aloud, even quietly. They become a little more your own.','Tous les sujets sont ouverts. Suivez votre curiosité.':'Every topic is open. Follow your curiosity.',
    'Les premiers pas':'First steps','Au quotidien':'Everyday life','Un peu plus loin':'A little further','Les bases prennent vie, un échange à la fois.':'The basics come alive, one exchange at a time.','Des situations que vous aurez envie de revivre.':'Situations you’ll want to return to.','Des histoires, des opinions, et surtout vos idées.':'Stories, opinions, and above all your ideas.','DÉJÀ EXPLORÉ · À REPRATIQUER':'ALREADY EXPLORED · PRACTISE AGAIN','VOTRE PROCHAINE DÉCOUVERTE':'YOUR NEXT DISCOVERY','CONVERSATION GUIDÉE':'GUIDED CONVERSATION',
    'Premiers mots':'First words','Se présenter, saluer et faire connaissance.':'Introduce yourself, greet people and get acquainted.','Un café, s’il vous plaît':'A coffee, please','Commander un espresso comme en Italie.':'Order an espresso, Italian style.','Une balade en ville':'A walk around town','Demander son chemin et trouver ses repères.':'Ask for directions and find your bearings.','À table !':'Time to eat!','Parler de ses goûts et choisir un bon plat.':'Talk about your tastes and choose a good dish.','La vie de tous les jours':'Everyday life','Raconter sa journée, ses habitudes et ses envies.':'Talk about your day, habits and wishes.','Prochaine escale':'Next stop','Prendre le train, réserver et préparer son voyage.':'Take the train, book a room and plan a trip.','Raconte-moi':'Tell me a story','Partager un souvenir et apprivoiser le passé.':'Share a memory and practise talking about the past.','À vous la parole':'Over to you','Une conversation libre, à votre rythme.':'An open conversation at your pace.','UN SUJET, MILLE FAÇONS DE LE DIRE':'ONE TOPIC, A THOUSAND WAYS TO SAY IT','De quoi parle-t-on ?':'What shall we talk about?','Choisissez une situation. Sofia vous y retrouve, à votre niveau.':'Choose a situation. Sofia meets you there, at your level.',
    'À VOTRE FAÇON':'YOUR WAY','Un professeur qui vous ressemble.':'A teacher who fits you.','Vos langues, votre rythme, et ce qui vous aide à apprendre.':'Your languages, your pace, and what helps you learn.','Ce choix s’applique aussi aux conversations en cours. En français, Help in English reste disponible.':'This also applies to ongoing conversations. French mode keeps the Help in English option.','Mon niveau de travail':'My practice level','Adapter les leçons à mes réponses':'Adapt lessons to my answers','Simplifier quand je bloque, avancer quand je suis à l’aise.':'Simplify when I’m stuck, move forward when I’m comfortable.','Ce que Sofia devrait retenir':'What Sofia should remember','Ces consignes accompagnent chaque leçon. Vos retours sur les réponses restent aussi dans votre export.':'These preferences accompany every lesson. Your response feedback is also kept in your export.',
    'Mon objectif quotidien':'My daily goal','Débit de la voix':'Speaking speed','Écouter les réponses de Sofia':'Play Sofia’s replies','Dialogue et explications utiles, avec les voix locales.':'Dialogue and useful explanations, with local voices.','Lire aussi les traductions automatiquement':'Also play translations automatically','Désactivé : touchez Écouter FR ou Listen EN sous une phrase. Les consignes du professeur restent parlées.':'When off, use Listen FR or Listen EN under a sentence. Teaching instructions still play.','Une touche d’humour':'A touch of humour','Quelques sourires dans la conversation, toujours bienveillants.':'A little gentle humour in the conversation.','Écoute du microphone':'Microphone input','Audio direct : un seul appel au professeur.':'Direct audio to the teacher, followed by phrase feedback.','Pause avant de répondre':'Pause before replying','En mode voix ouverte uniquement.':'In hands-free mode only.','Afficher les microphones':'Show microphones','Microphone système par défaut':'Default system microphone','Microphone sélectionné':'Selected microphone','Le modèle local de Sofia':'Sofia’s local model','Les modèles cloud sont exclus. Aucune installation automatique.':'Cloud models are excluded. No automatic installation.','Enregistrer mes préférences':'Save my preferences','Vos préférences sont enregistrées.':'Your preferences are saved.',
    'Tout doucement':'Very slowly','Un peu plus lent':'A little slower','Naturel':'Natural','Plus rapide':'Faster','Tout se passe ici.':'Everything happens here.','Professeur':'Teacher','Calcul du modèle':'Model processing','Mémoire GPU du modèle':'Model GPU memory','Audio natif':'Native audio','Voix Piper':'Piper voices','Stockage':'Storage','Disponible':'Available','À vérifier':'Check needed','Pris en charge':'Supported','Indisponible':'Unavailable','Non chargé':'Not loaded','En attente':'Waiting','Vérifier':'Check','Préparer Sofia':'Get Sofia ready','La suite de votre apprentissage':'Your next learning steps','Exporter toutes mes données':'Export all my data','Exporter mes données':'Export my data',
    'LES MOTS QUI VOUS ACCOMPAGNENT':'WORDS TO TAKE WITH YOU','Mon petit carnet':'My notebook','Une expression entendue. Un mot à retrouver. Un souvenir de conversation.':'An expression you heard. A word to find again. A memory from a conversation.','Chercher un mot, une expression…':'Search for a word or expression…','Chercher dans le carnet':'Search my notebook','Ajouter':'Add','Votre expression':'Your expression','Une nouvelle découverte':'A new discovery','Gardez ce que vous avez envie de retrouver.':'Save what you’d like to find again.','Mot ou expression':'Word or expression','Sens en français':'Meaning in French','Sens en anglais':'Meaning in English','Un contexte, une astuce, un souvenir':'A context, a tip, a memory','Garder dans mon carnet':'Save to my notebook','Traduire cette expression avec Sofia':'Translate this expression with Sofia','Sofia traduit…':'Sofia is translating…','Fermer':'Close','Une expression de plus dans votre carnet.':'Another expression in your notebook.',
    'LES PETITS PAS COMPTENT':'SMALL STEPS COUNT','Regardez le chemin parcouru.':'Look how far you’ve come.','XP de pratique':'Practice XP','jours de suite':'days in a row','leçons terminées':'completed lessons','expressions gardées':'saved expressions','Votre semaine en mots':'Your week in words','XP / JOUR':'XP / DAY','Votre niveau de travail':'Your practice level','Sofia adapte la difficulté à vos réponses. Le niveau choisi est un repère de pratique, pas une certification.':'Sofia adapts difficulty to your answers. Your chosen level is a practice guide, not a certification.','Ajuster mon niveau':'Adjust my level','Vos dernières conversations':'Your recent conversations','Votre première conversation écrira le début de cette histoire.':'Your first conversation will start this story.',
    'Sofia prépare sa réponse…':'Sofia is preparing her reply…','Sofia vous écoute…':'Sofia is listening…','Whisper transcrit votre phrase…':'Whisper is transcribing your words…','Leçon validée. On garde le fil avec Sofia !':'Lesson completed. Keep chatting with Sofia!','Leçon validée ! La conversation continue.':'Lesson completed! The conversation continues.','Une idée pour mieux apprendre ?':'An idea for better learning?','Ce retour sera conservé avec la conversation pour améliorer vos futures leçons.':'This feedback stays with the conversation to help improve future lessons.','Votre remarque':'Your feedback','Garder ce retour':'Save feedback','Votre retour est sauvegardé.':'Your feedback is saved.','L’appui en français reprend dès la prochaine réponse.':'French support starts again with the next reply.'
  };
  let locale='fr', teacherName='Sofia';
  const originals=new WeakMap();
  const skip='script,style,textarea,input,[data-verbatim],.phrase-highlight,.corrected-phrase strong,.phrase-feedback p,.correction,.word-heading h3,.word-card p,.notebook-word,.notebook-translation,.coffee-subject,.coffee-resume strong,.history-item strong,.memory-panel p,.memory-panel .memory-next span,#correction-panel .eyebrow,#phrase-panel p.subtle,.requested-translation';
  function translate(text){
    const value=text.trim();let changed=en[value];
    if(changed===undefined){
      changed=value
        .replace(/^Sofia · le salon café$/,'Sofia · coffee room')
        .replace(/^Sofia · (.+)$/,(_,title)=>'Sofia · '+(en[title]||title))
        .replace(/^(🇮🇹|🇫🇷|🇬🇧) (italien|français|anglais) · appui en (français|anglais)$/u,(_,flag,target,base)=>`${flag} ${{italien:'Italian',français:'French',anglais:'English'}[target]} · ${base==='français'?'French':'English'} support`)
        .replace(/^(.+), on s’y met \?$/, '$1, shall we begin?')
        .replace(/^Un peu d’(.+), beaucoup de découvertes\.$/,'A little $1, a lot to discover.')
        .replace(/^Depuis le français$/,'From French').replace(/^Depuis l’anglais$/,'From English')
        .replace(/^Sofia suit vos idées et vous aide à trouver vos mots en (.+)\.$/,'Sofia follows your ideas and helps you find your words in $1.')
        .replace(/^Votre pratique en (.+), conversation après conversation\.$/,'Your $1 practice, conversation by conversation.')
        .replace(/^(\d+) échanges · vos mots font leur chemin$/,'$1 exchanges · your words are finding their way')
        .replace(/^(\d+) échanges · la conversation continue$/,'$1 exchanges · the conversation continues')
        .replace(/^(\d+) échanges · 3 réponses minimum, puis validation selon vos acquis$/,'$1 exchanges · at least 3 replies, then completion based on your progress')
        .replace(/^\+(\d+) XP · Un pas de plus !$/,'+$1 XP · One step further!')
        .replace(/^(\d+) min · Conversation$/,'$1 min · Conversation')
        .replace(/^(\d+) XP · (\d+) échanges$/,'$1 XP · $2 exchanges')
        .replace(/^(\d+) échanges · /,'$1 exchanges · ')
        .replace(/^([123])\s+(Les premiers pas|Au quotidien|Un peu plus loin)$/,(_,n,title)=>n+'  '+en[title])
        .replace(/^(A[012]|B[12]) · (Je commence|Quelques bases|Je me débrouille|Je converse|J’approfondis)$/,(_,level,name)=>level+' · '+({'Je commence':'Starting out','Quelques bases':'Some basics','Je me débrouille':'Getting by','Je converse':'Conversational','J’approfondis':'Going further'}[name]))
        .replace(/^Premier token · /,'First token · ').replace(/^Réponse complète · /,'Full reply · ')
        .replace(/ · votre professeur$/,' · your teacher')
        .replace(/^([A-Z]{2}) · CONSEIL$/,'$1 · TIP').replace(/^([A-Z]{2}) · TRADUCTION$/,'$1 · TRANSLATION')
        .replace(/^Tout reste ici · /,'Everything stays here · ')
        .replace(/ · Non chargé$/,' · Not loaded').replace(/ · Inconnu$/,' · Unknown')
        .replace(/^(\d+) Mo$/,'$1 MB')
        .replace(/^Serveur local déconnecté$/,'Local server disconnected');
      if(changed!==value)changed=changed.replace(/\bitalien\b/g,'Italian').replace(/\bfrançais\b/g,'French').replace(/\banglais\b/g,'English');
    }
    return text.replace(value,changed);
  }
  function italian(text){
    const value=text.trim(), labels=window.italianUI;
    const translated=labels[value]??value
      .replace(/^🇬🇧 anglais · appui en italien$/u,'🇬🇧 inglese · supporto in italiano')
      .replace(/^Sofia · le salon café$/,'Sofia · pausa caffè')
      .replace(/^Sofia · (.+)$/,(_,title)=>'Sofia · '+(labels[title]||title))
      .replace(/ · votre professeur$/,' · insegnante')
      .replace(/^(\d+) échanges · vos mots font leur chemin$/,'$1 scambi · i tuoi progressi')
      .replace(/^(\d+) échanges · la conversation continue$/,'$1 scambi · la conversazione continua')
      .replace(/^(\d+) échanges · 3 réponses minimum, puis validation selon vos acquis$/,'$1 scambi · almeno 3 risposte, poi verifica dei progressi')
      .replace(/^\+(\d+) XP · Un pas de plus !$/,'+$1 XP · Un altro passo!')
      .replace(/^(\d+) min · Conversation$/,'$1 min · Conversazione')
      .replace(/^(\d+) XP · (\d+) échanges$/,'$1 XP · $2 scambi')
      .replace(/^(0?[123])\s+(Les premiers pas|Au quotidien|Un peu plus loin)$/,(_,n,title)=>n+'  '+(labels[title]||title))
      .replace(/^(A[012]|B[12]) · anglais$/,'$1 · inglese')
      .replace(/^(A[012]|B[12]) · (Je commence|Quelques bases|Je me débrouille|Je converse|J’approfondis)$/,(_,level,name)=>level+' · '+({'Je commence':'Inizio','Quelques bases':'Basi','Je me débrouille':'Me la cavo','Je converse':'Conversazione','J’approfondis':'Approfondisco'}[name]))
      .replace(/^([A-Z]{2}) · CONSEIL$/,'$1 · CONSIGLIO').replace(/^([A-Z]{2}) · TRADUCTION$/,'$1 · TRADUZIONE')
      .replace(/^Tout reste ici · /,'Tutto in locale · ')
      .replace(/ · Non chargé$/,' · Non caricato').replace(/ · Inconnu$/,' · Sconosciuto')
      .replace(/^(\d+) Mo$/,'$1 MB');
    return text.replace(value,translated);
  }
  function applyText(node,attribute){
    const current=attribute?node.getAttribute(attribute):node.nodeValue;if(!current)return;
    const key=attribute||'text';let records=originals.get(node)||{};let record=records[key];
    if(!record||current!==record.last)record={source:current,last:current};
    const desired=(locale==='en'?translate(record.source):locale==='it'?italian(record.source):record.source).replace(/\bSofia\b/g,teacherName).replace(/\bSOFIA\b/g,teacherName.toUpperCase());
    record.last=desired;records[key]=record;originals.set(node,records);
    if(current!==desired){if(attribute)node.setAttribute(attribute,desired);else node.nodeValue=desired;}
  }
  let observer;
  function localize(){
    observer?.disconnect();
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      const node=walker.currentNode,parent=node.parentElement;
      if(!parent||parent.closest(skip))continue;
      if(parent.closest('.bubble')&&!parent.closest('.segment-tools,.segment-language'))continue;
      applyText(node);
    }
    document.querySelectorAll('[placeholder],[title],[aria-label]').forEach(el=>['placeholder','title','aria-label'].forEach(attr=>applyText(el,attr)));
    document.documentElement.lang=locale;
    observer?.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['placeholder','title','aria-label']});
  }
  window.setSupportLocale=(base,name='Sofia')=>{locale=['en','it'].includes(base)?base:'fr';teacherName=name;localize();};
  observer=new MutationObserver(localize);
  localize();
})();
