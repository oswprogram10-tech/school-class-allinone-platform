// CI uses its pinned bundled Chromium; Windows local checks may use isolated Chrome.
const fs=require('node:fs');
const options={headless:true,args:['--disable-dev-shm-usage']};
if(process.env.TEST_BROWSER_EXECUTABLE)options.executablePath=process.env.TEST_BROWSER_EXECUTABLE;
else if(process.platform==='win32'&&fs.existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe'))options.executablePath='C:/Program Files/Google/Chrome/Application/chrome.exe';
module.exports=options;
