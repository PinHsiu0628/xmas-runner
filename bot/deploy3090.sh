#!/bin/zsh
# Everything the bench on the 3090 needs, in one go (a half-updated copy once made games go missing)
cd "$(dirname "$0")/.."; R='xmas3090:C:/Users/USER/Desktop/xmas-runner-main'
scp -q index.html $R/ && scp -q js/*.js $R/js/ && scp -q bot/{brain,safety,testbench,headless,torchdev}.py bot/harness.js bot/apptest_cases.json $R/bot/ && scp -q bot/validation/memory_open.json $R/bot/validation/ && ssh -n xmas3090 "if not exist C:\\Users\\USER\\Desktop\\xmas-runner-main\\bot\\hist mkdir C:\\Users\\USER\\Desktop\\xmas-runner-main\\bot\\hist" && scp -qr bot/hist/{h0213,h0508,h2243,h0036,base,final,final2} $R/bot/hist/ \
 && scp -q bot/imitate/*.py $R/bot/imitate/ && scp -q bot/hazard/*.py $R/bot/hazard/ && scp -q bot/realdata/*.py bot/realdata/*.js bot/realdata/course.json $R/bot/realdata/ && echo deployed
# the courses are many small files (6 minutes): only with ./deploy3090.sh courses
[ "$1" = courses ] && scp -qr bot/realdata/manifests $R/bot/realdata/ && echo courses copied
true
