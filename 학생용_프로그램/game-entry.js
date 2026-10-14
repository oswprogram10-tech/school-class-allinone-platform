'use strict';
async function loadClassGames(){
  const list=document.getElementById('classGames'),message=document.getElementById('gameMessage');list.replaceChildren();
  try{const response=await fetch('/api/games/participation',{cache:'no-store'}),data=await response.json();if(!response.ok)throw Error(data.error);for(const game of data.games){const card=document.createElement('p'),link=document.createElement('a');link.href=game.path;link.textContent=game.title+' · '+game.mode;card.append(link);list.append(card);}message.textContent=data.games.length?'참여할 게임을 선택하세요.':'지금 참여 가능한 게임이 없습니다. 선생님께 확인하세요.';}catch(error){message.textContent=error.message||'게임 목록을 확인하지 못했습니다.';}
}
document.getElementById('refreshGames').addEventListener('click',loadClassGames);loadClassGames();
