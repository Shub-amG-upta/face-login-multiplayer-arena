document.addEventListener('DOMContentLoaded', () => {
  fetchLeaderboard();
});

async function fetchLeaderboard() {
  const tbody = document.getElementById('leaderboardBody');
  
  try {
    const response = await fetch('/api/leaderboard');
    if (!response.ok) {
      throw new Error('Network response was not ok');
    }
    
    const players = await response.json();
    tbody.innerHTML = '';
    
    if (players.length === 0) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty">No players registered yet.</td></tr>';
      return;
    }
    
    players.forEach((player, index) => {
      const rank = index + 1;
      const tr = document.createElement('tr');
      
      let rankClass = 'rank';
      let rankDisplay = rank;
      
      if (rank === 1) {
        rankClass = 'rank rank-1';
        rankDisplay = '🏆 1';
      } else if (rank === 2) {
        rankClass = 'rank rank-2';
        rankDisplay = '🥈 2';
      } else if (rank === 3) {
        rankClass = 'rank rank-3';
        rankDisplay = '🥉 3';
      }
      
      tr.innerHTML = `
        <td class="${rankClass}">${rankDisplay}</td>
        <td style="font-weight: 500">${escapeHtml(player.name)}</td>
        <td style="color: var(--text-secondary)">${escapeHtml(player.uid)}</td>
        <td class="elo">${player.elo_rating}</td>
      `;
      tbody.appendChild(tr);
    });
    
  } catch (error) {
    console.error('Failed to fetch leaderboard:', error);
    tbody.innerHTML = '<tr><td colspan="4" class="empty" style="color: var(--danger)">Failed to load leaderboard data. Please try again later.</td></tr>';
  }
}

function escapeHtml(unsafe) {
  if (!unsafe) return "";
  return unsafe
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
